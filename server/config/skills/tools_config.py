#File for configuring the application tools in memory 
from aiohttp import ClientSession
from agentmail import AgentMail
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker
)
from server.models.relational.agent.agent_address import AgentAddress
from server.models.relational.users.user import Users
from server.models.relational.delegations.objectives import Objective
from server.models.relational.conversations.conversation_thread import ConversationThread
from server.models.relational.delegations.tickets import Ticket
from server.application.agent.tools.definitions.progress_update import save_conversation_progress
from server.application.services.webhooks.agentmail_approval import approval_key
from server.application.services.webhooks.event_log import log_mail
from server.config.database import CacheDatabase, CacheValueType, InterventionQueues
from server.application.agent.tools.definitions.email.intervene_user import (
    build_intervention,
    queue_intervention,
    queue_completion,
    complete_delegation
)
from server.application.agent.triage_agent import (
    ContextInput,
    ConversationContext
)
from server.application.agent.tools.definitions.email.initiate_email import (
    send_initial_email,
    send_email_engine_initial_email,
    save_sent_objective
)
from server.application.agent.tools.definitions.email.reply_email import (
    ticket_email_thread_key,
    retrieve_conversation_object_id,
    send_agentmail_reply,
    send_reply_email,
    create_thread_document
)
from uuid import UUID, uuid4
import json
import logging

logger = logging.getLogger(__name__)

"""Function factory for the defined helpers"""
#factory -> binds shared application resources to the agent tools
async def configure_tools(session_factory:async_sessionmaker[AsyncSession],
                          http_client:ClientSession,
                          email_engine_url:str | None,
                          email_engine_access_token:str,
                          agent_mail_client:AgentMail | None=None, *,
                          intervention_queues:InterventionQueues,
                          cache_db:CacheDatabase):
    #saving optional progress without losing the tool's action result
    async def finish_tool(result:dict[str, str | None],
                          conversation_thread_id:UUID | str,
                          progress_summary:str | None,
                          progress_name:str | None) -> str:
        if isinstance(progress_summary, str) and progress_summary.strip():
            try:
                await save_conversation_progress(
                    conversation_thread_id=UUID(str(conversation_thread_id)),
                    progress_summary=progress_summary,
                    progress_name=progress_name
                )
            except Exception:
                logger.exception('Unable to save progress for conversation %s', conversation_thread_id)
                result['progress_error'] = 'The action succeeded, but the progress update could not be saved.'

        return json.dumps(result)

    #tool wrapper -> sends the reply and stores the thread message
    async def reply_to_email(reply_text:str, *,
                             context:ConversationContext,
                             source:ContextInput,
                             user_id:UUID,
                             message_id:str,
                             email_engine_account_id:str,
                             progress_summary:str | None=None,
                             progress_name:str | None=None) -> str:
        try:
            if not context.thread_id:
                return 'A conversation thread ID is required to reply.'

            if not email_engine_url or not email_engine_account_id:
                return 'An EmailEngine URL and account ID are required to reply.'

            #retrieving the SQL conversation ID for the delegated thread
            async with session_factory() as session_db:
                conversation = json.loads(await retrieve_conversation_object_id(
                    session_db=session_db,
                    thread_id=context.thread_id,
                    user_id=user_id
                ))
            response = await send_reply_email(
                base_url=email_engine_url,
                account_id=email_engine_account_id,
                access_token=email_engine_access_token,
                message_id=message_id,
                reply_text=reply_text,
                http_client=http_client
            )
        except Exception as error:
            log_mail('mail.outbound.failed', failed=True, provider='email_engine', action='reply',
                     thread_id=context.thread_id, error=type(error).__name__)
            return str(error) or 'Unable to process the email reply.'

        delivery = {'status':'queued', 'queue_id':response.get('queueId') if isinstance(response, dict) else None}
        log_mail('mail.outbound.queued', provider='email_engine', action='reply', thread_id=context.thread_id)
        outbound_id = response.get('messageId') if isinstance(response, dict) else None
        if context.thread_id.startswith('ticket-email:') and isinstance(outbound_id, str) and outbound_id:
            try:
                async with session_factory() as session_db, session_db.begin():
                    await session_db.execute(update(ConversationThread).where(
                        ConversationThread.id == UUID(conversation['conversation_thread_id']),
                        ConversationThread.user_id == user_id,
                        ConversationThread.thread_id == context.thread_id
                    ).values(thread_id=ticket_email_thread_key(email_engine_account_id, outbound_id)))
            except Exception:
                logger.exception('Unable to update the provisional thread after the reply was queued.')
                delivery['thread_error'] = 'The reply was queued, but its thread reference could not be updated.'

        try:
            #storing the incoming message and the reply
            await create_thread_document(
                users={'user':context.user_channel, 'user_contact':context.other_channel},
                messages={'incoming':source.current_email, 'replying':reply_text},
                conversational_id=conversation['conversation_thread_id']
            )
        except Exception as error:
            detail = str(error) or 'Unable to save the thread message.'
            return f'EmailEngine queued the reply. Do not send it again. Saving it to the thread failed: {detail}'

        return await finish_tool(
            delivery,
            conversation['conversation_thread_id'],
            progress_summary,
            progress_name
        )

    #tool wrapper -> replies from the agent's AgentMail inbox
    async def reply_to_agentmail_email(reply_text:str, *,
                             context:ConversationContext,
                             source:ContextInput,
                             user_id:UUID,
                             message_id:str,
                             agent_mail_inbox_id:str,
                             idempotency_key:str | None=None,
                             progress_summary:str | None=None,
                             progress_name:str | None=None) -> str:
        try:
            if not context.thread_id:
                return 'A conversation thread ID is required to reply.'

            if agent_mail_client is None or not agent_mail_inbox_id:
                return 'An AgentMail client and inbox ID are required to reply.'

            #retrieving the SQL conversation ID for the delegated thread
            async with session_factory() as session_db:
                conversation = json.loads(await retrieve_conversation_object_id(
                    session_db=session_db,
                    thread_id=context.thread_id,
                    user_id=user_id
                ))
            response = await send_agentmail_reply(
                agent_mail_client=agent_mail_client,
                inbox_id=agent_mail_inbox_id,
                message_id=message_id,
                reply_text=reply_text,
                **({'idempotency_key':idempotency_key} if idempotency_key else {})
            )
        except Exception as error:
            log_mail('mail.outbound.failed', failed=True, provider='agentmail', action='reply',
                     thread_id=context.thread_id, error=type(error).__name__)
            return str(error) or 'Unable to process the AgentMail reply.'

        log_mail('mail.outbound.sent', provider='agentmail', action='reply', thread_id=response.thread_id)
        try:
            #storing the incoming message and the reply
            await create_thread_document(
                users={'user':context.user_channel, 'user_contact':context.other_channel},
                messages={'incoming':source.current_email, 'replying':reply_text},
                conversational_id=conversation['conversation_thread_id']
            )
        except Exception as error:
            detail = str(error) or 'Unable to save the thread message.'
            return f'AgentMail sent the reply. Do not send it again. Saving it to the thread failed: {detail}'

        return await finish_tool({
            'status':'sent',
            'message_id':response.message_id,
            'thread_id':response.thread_id
        }, conversation['conversation_thread_id'], progress_summary, progress_name)

    #tool wrapper -> starts a conversation from the user's connected inbox
    async def initiate_email(subject:str,
                             email_text:str, *,
                             payload_key:str,
                             progress_summary:str | None=None,
                             progress_name:str | None=None) -> str:
        if not email_engine_url:
            return 'An EmailEngine URL is required to initiate an email.'

        try:
            cached = await cache_db.retrieve(payload_key)
            if not cached:
                return 'The pending objective was not found.'

            objective = json.loads(cached)
            if objective['channel'] != 'email_engine':
                return 'This objective uses AgentMail. Use the AgentMail send tool.'

            account_id = objective['address_id']
            message_id = f"<{uuid4()}@{objective['sender'].rsplit('@', 1)[1]}>"
            pending = json.dumps({
                'payload_key':payload_key,
                'message_id':message_id,
                'subject':subject,
                'email_text':email_text,
                'progress_summary':progress_summary,
                'progress_name':progress_name
            })
            #staging the message before submitting so an early webhook can match it
            await cache_db.insert_list_item(f'agent:objective:{account_id}', pending, CacheValueType.PENDING_EMAIL)
            response = await send_email_engine_initial_email(
                base_url=email_engine_url,
                account_id=account_id,
                access_token=email_engine_access_token,
                recipient_address=objective['recipients'],
                subject=subject,
                email_text=email_text,
                http_client=http_client,
                message_id=message_id
            )
        except Exception as error:
            log_mail('mail.outbound.failed', failed=True, provider='email_engine', action='initiate',
                     error=type(error).__name__)
            return f'Unable to confirm submission. Do not resend automatically: {error}'

        log_mail('mail.outbound.queued', provider='email_engine', action='initiate', objective_id=objective['id'])
        return json.dumps({'status':'queued', 'message_id':message_id, 'queue_id':response.get('queueId')})

    #tool wrapper -> starts a conversation from the agent's AgentMail inbox
    async def initiate_agentmail_email(subject:str,
                                       email_text:str, *,
                                       payload_key:str,
                                       progress_summary:str | None=None,
                                       progress_name:str | None=None) -> str:
        try:
            cached = await cache_db.retrieve(payload_key)
            if not cached or agent_mail_client is None:
                return 'The pending objective or AgentMail client was not found.'

            objective = json.loads(cached)
            if objective['channel'] != 'agentmail':
                return 'This objective uses a connected inbox. Use the EmailEngine send tool.'

            response = await send_initial_email(
                agent_mail_client=agent_mail_client,
                inbox_id=objective['sender'],
                recipient_address=objective['recipients'],
                subject=subject,
                email_text=email_text,
                idempotency_key=objective['id']
            )
        except Exception as error:
            log_mail('mail.outbound.failed', failed=True, provider='agentmail', action='initiate',
                     error=type(error).__name__)
            return str(error) or 'Unable to initiate the email through AgentMail.'

        log_mail('mail.outbound.sent', provider='agentmail', action='initiate',
                 objective_id=objective['id'], thread_id=response.thread_id)
        try:
            async with session_factory() as session_db, session_db.begin():
                await save_sent_objective(
                    session_db, objective, response.thread_id, response.message_id,
                    subject, email_text, progress_summary, progress_name,
                    connected_email=False
                )
        except Exception as error:
            log_mail('mail.outbound.persistence_failed', failed=True, provider='agentmail',
                     action='initiate', thread_id=response.thread_id, error=type(error).__name__)
            return f'AgentMail sent the email. Do not send it again. Saving the conversation failed: {error}'

        return json.dumps({'status':'sent', 'message_id':response.message_id, 'thread_id':response.thread_id})

    #tool wrapper -> requests confirmation for the current conversation
    async def intervene_email(summary:str,
                              confirmation_question:str, *,
                              context:ConversationContext,
                              user_id:UUID,
                              user_address:str,
                              agent_address:str,
                              via_agentmail:bool=False,
                              source:ContextInput | None=None,
                              message_id:str | None=None,
                              email_engine_account_id:str | None=None,
                              progress_summary:str | None=None,
                              progress_name:str | None=None) -> str:
        try:
            if not context.thread_id:
                return 'A conversation thread ID is required to request confirmation.'

            #Use the persisted thread to authorize the owner and select the delivery channel.
            async with session_factory() as session_db:
                query = await session_db.execute(
                    select(ConversationThread, Users.email)
                    .join(Users, Users.id == ConversationThread.user_id)
                    .join(AgentAddress, AgentAddress.id == ConversationThread.agent_address_id)
                    .where(ConversationThread.thread_id == context.thread_id,
                           ConversationThread.user_id == user_id,
                           AgentAddress.user_id == user_id,
                           AgentAddress.agent_inbox_id == agent_address)
                )
                owned = query.one_or_none()
            if not owned or not source or not message_id:
                return 'The owned conversation and original message are required to request confirmation.'
            thread, registered_email = owned
            is_agentmail = thread.user_address_id is None
            if is_agentmail != via_agentmail:
                return 'The intervention channel does not match the conversation.'

            if is_agentmail:
                resume = {'provider':'agentmail', 'source':source.model_dump(),
                          'source_email':source.current_email, 'message_id':message_id,
                          'sender':context.other_channel}
                item = build_intervention(thread.id, thread.thread_id, registered_email,
                                          agent_address, summary, confirmation_question, resume)
                intervention_id = item['id']
                if not agent_mail_client:
                    return 'AgentMail is not available for the approval email.'
                try:
                    response = await send_initial_email(
                        agent_mail_client=agent_mail_client,
                        inbox_id=agent_address,
                        recipient_address=registered_email,
                        subject=f'Wim needs your confirmation [{intervention_id[:8]}]',
                        email_text=f'{summary.strip()}\n\n{confirmation_question.strip()}',
                        idempotency_key=intervention_id
                    )
                    log_mail('mail.outbound.sent', provider='agentmail', action='approval',
                             thread_id=response.thread_id, intervention_id=intervention_id)
                    await cache_db.insert_once(
                        approval_key(agent_address, response.thread_id),
                        json.dumps({
                            **resume, 'thread_id':thread.thread_id, 'summary':summary,
                            'question':confirmation_question, 'intervention_id':intervention_id,
                            'intervention':item, 'approval_message_id':response.message_id
                        }),
                        CacheValueType.INTERVENTION
                    )
                except Exception as error:
                    log_mail('mail.approval.delivery_failed', failed=True, provider='agentmail',
                             intervention_id=intervention_id, error=type(error).__name__)
                    return json.dumps({'status':'unconfirmed', 'intervention_id':intervention_id})
                result = {'status':'sent', 'intervention_id':intervention_id}
            else:
                if str(thread.user_address_id) != email_engine_account_id:
                    return 'The connected mailbox does not match the conversation.'
                resume = {'provider':'email_engine', 'source':source.model_dump(), 'message_id':message_id,
                          'account_id':email_engine_account_id, 'sender':context.other_channel}
                intervention_id = await queue_intervention(
                    intervention_queues=intervention_queues,
                    cache_db=cache_db,
                    user_id=user_id,
                    conversation_thread_id=thread.id,
                    thread_id=thread.thread_id,
                    message_to=user_address,
                    message_from=agent_address,
                    summary=summary,
                    confirmation_question=confirmation_question,
                    resume=resume
                )
                result = {'status':'queued', 'intervention_id':intervention_id}
                log_mail('mail.approval.queued', thread_id=thread.thread_id, intervention_id=intervention_id)
        except Exception as error:
            return str(error) or 'Unable to send the confirmation question.'

        return await finish_tool(
            result,
            thread.id,
            progress_summary,
            progress_name
        )

    #queuing a completion notice for an existing delegation
    async def report_completion(summary:str,
                                thread_id:str,
                                delegation:Ticket | Objective,
                                provider:str,
                                progress_summary:str | None,
                                progress_name:str | None) -> str:
        user_id = delegation.user_id
        try:
            async with session_factory() as session_db:
                conversation = json.loads(await retrieve_conversation_object_id(
                    session_db=session_db,
                    thread_id=thread_id,
                    user_id=user_id
                ))
                goal = await complete_delegation(session_db, delegation, summary)
        except Exception as error:
            return str(error) or 'Unable to complete the delegation.'

        if goal is None:
            return json.dumps({'status':'already_completed'})

        try:
            completion_id = await queue_completion(
                intervention_queues=intervention_queues,
                cache_db=cache_db,
                user_id=user_id,
                conversation_thread_id=UUID(conversation['conversation_thread_id']),
                thread_id=thread_id,
                provider=provider,
                goal=goal,
                summary=summary.strip()
            )
        except Exception:
            return await finish_tool(
                {'status':'completed', 'notification':'failed'},
                conversation['conversation_thread_id'],
                progress_summary,
                progress_name
            )

        return await finish_tool(
            {'status':'completed', 'notification':'queued', 'completion_id':completion_id},
            conversation['conversation_thread_id'],
            progress_summary,
            progress_name
        )

    #tool wrapper -> reports completion for a connected inbox conversation
    async def complete_email(summary:str, *, thread_id:str, delegation:Ticket | Objective,
                             progress_summary:str | None=None,
                             progress_name:str | None=None) -> str:
        return await report_completion(summary, thread_id, delegation, 'email_engine', progress_summary, progress_name)

    #tool wrapper -> reports completion for an AgentMail conversation
    async def complete_agentmail_email(summary:str, *, thread_id:str, delegation:Ticket | Objective,
                                       progress_summary:str | None=None,
                                       progress_name:str | None=None) -> str:
        return await report_completion(summary, thread_id, delegation, 'agentmail', progress_summary, progress_name)

    #registering the email tools by name
    return {
        'reply_to_email':reply_to_email,
        'reply_to_agentmail_email':reply_to_agentmail_email,
        'initiate_email':initiate_email,
        'initiate_agentmail_email':initiate_agentmail_email,
        'intervene_email':intervene_email,
        'complete_email':complete_email,
        'complete_agentmail_email':complete_agentmail_email
    }
