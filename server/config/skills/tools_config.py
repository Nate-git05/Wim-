#File for configuring the application tools in memory 
from aiohttp import ClientSession
from agentmail import AgentMail
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker
)
from server.models.relational.delegations.objectives import Objective
from server.models.relational.delegations.tickets import Ticket
from server.application.agent.tools.definitions.progress_update import save_conversation_progress
from server.config.database import CacheDatabase, InterventionQueues
from server.application.agent.tools.definitions.email.intervene_user import (
    retrieve_intervention_user_id,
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
    create_conversation_node,
    create_initial_thread_document
)
from server.application.agent.tools.definitions.email.reply_email import (
    retrieve_conversation_object_id,
    send_agentmail_reply,
    send_reply_email,
    create_thread_document
)
from uuid import UUID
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
            return str(error) or 'Unable to process the email reply.'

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

        queue_id = response.get('queueId') if isinstance(response, dict) else None
        return await finish_tool(
            {'status':'queued', 'queue_id':queue_id},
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
                reply_text=reply_text
            )
        except Exception as error:
            return str(error) or 'Unable to process the AgentMail reply.'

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

    #saving the first message and linking the conversation to the existing channels
    async def save_initial_conversation(objective:Objective,
                                        conversation_thread_id:UUID,
                                        subject:str,
                                        email_text:str,
                                        delivery_result:dict[str, str | None],
                                        progress_summary:str | None,
                                        progress_name:str | None) -> str:
        try:
            message_id = delivery_result.get('message_id')
            if not message_id:
                raise ValueError('The provider did not return a message ID.')

            await create_initial_thread_document(
                conversation_thread_id=conversation_thread_id,
                message_id=message_id,
                sender_address=objective.user,
                recipient_address=objective.contact_user,
                email_text=email_text
            )
            await create_conversation_node(
                conversation_thread_id=conversation_thread_id,
                sender_address=objective.user,
                recipient_address=objective.contact_user,
                subject=subject
            )
        except Exception as error:
            detail = str(error) or 'Unable to save the conversation.'
            delivery_result['error'] = f'The email was {delivery_result["status"]}. Do not send it again. Saving the conversation failed: {detail}'

        delivery_result['conversation_thread_id'] = str(conversation_thread_id)
        if 'error' in delivery_result:
            return json.dumps(delivery_result)

        return await finish_tool(delivery_result, conversation_thread_id, progress_summary, progress_name)

    #tool wrapper -> starts a conversation from the user's connected inbox
    async def initiate_email(subject:str,
                             email_text:str, *,
                             objective:Objective,
                             conversation_thread_id:UUID,
                             email_engine_account_id:str,
                             progress_summary:str | None=None,
                             progress_name:str | None=None) -> str:
        try:
            if not email_engine_url or not email_engine_account_id:
                return 'An EmailEngine URL and account ID are required to initiate an email.'

            response = await send_email_engine_initial_email(
                base_url=email_engine_url,
                account_id=email_engine_account_id,
                access_token=email_engine_access_token,
                recipient_address=objective.contact_user,
                subject=subject,
                email_text=email_text,
                http_client=http_client
            )
        except Exception as error:
            return str(error) or 'Unable to initiate the email through EmailEngine.'

        return await save_initial_conversation(objective, conversation_thread_id, subject, email_text, {
            'status':'queued',
            'message_id':response.get('messageId') if isinstance(response, dict) else None,
            'queue_id':response.get('queueId') if isinstance(response, dict) else None
        }, progress_summary, progress_name)

    #tool wrapper -> starts a conversation from the agent's AgentMail inbox
    async def initiate_agentmail_email(subject:str,
                                       email_text:str, *,
                                       objective:Objective,
                                       conversation_thread_id:UUID,
                                       agent_mail_inbox_id:str,
                                       progress_summary:str | None=None,
                                       progress_name:str | None=None) -> str:
        try:
            if agent_mail_client is None or not agent_mail_inbox_id:
                return 'An AgentMail client and inbox ID are required to initiate an email.'

            response = await send_initial_email(
                agent_mail_client=agent_mail_client,
                inbox_id=agent_mail_inbox_id,
                recipient_address=objective.contact_user,
                subject=subject,
                email_text=email_text
            )
        except Exception as error:
            return str(error) or 'Unable to initiate the email through AgentMail.'

        return await save_initial_conversation(objective, conversation_thread_id, subject, email_text, {
            'status':'sent',
            'message_id':response.message_id,
            'thread_id':response.thread_id
        }, progress_summary, progress_name)

    #tool wrapper -> requests confirmation for the current conversation
    async def intervene_email(summary:str,
                              confirmation_question:str, *,
                              context:ConversationContext,
                              user_id:UUID,
                              user_address:str,
                              agent_address:str,
                              progress_summary:str | None=None,
                              progress_name:str | None=None) -> str:
        try:
            if not context.thread_id:
                return 'A conversation thread ID is required to request confirmation.'

            #following the agent address to the user who owns it
            owner_id = await retrieve_intervention_user_id(agent_address)
            if owner_id != user_id:
                return 'The agent address does not belong to the delegating user.'

            #retrieving the SQL thread for the delegating user
            async with session_factory() as session_db:
                conversation = json.loads(await retrieve_conversation_object_id(
                    session_db=session_db,
                    thread_id=context.thread_id,
                    user_id=owner_id
                ))

            intervention_id = await queue_intervention(
                intervention_queues=intervention_queues,
                cache_db=cache_db,
                user_id=owner_id,
                conversation_thread_id=UUID(conversation['conversation_thread_id']),
                thread_id=context.thread_id,
                message_to=user_address,
                message_from=agent_address,
                summary=summary,
                confirmation_question=confirmation_question
            )
        except Exception as error:
            return str(error) or 'Unable to queue the intervention.'

        return await finish_tool(
            {'status':'queued', 'intervention_id':intervention_id},
            conversation['conversation_thread_id'],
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
