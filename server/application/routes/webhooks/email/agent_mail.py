#File for the webhooks for the agent mail API 
from fastapi.routing import APIRouter
from fastapi.exceptions import HTTPException
from fastapi import Depends
from server.dependency.dependencies import (
    get_cache_db,
    get_relational_database,
    get_triage_agent,
    retrieve_reasoning_agent,
    get_agentmail_client, 
    get_agent_skills
)
from server.application.services.webhooks.agentmail_utils import (
    cache_key_events,
    cache_key_recieved,
    validate_agent_mail_events,
    validate_agent_mail_recived_webhook,
    check_if_address_in_graph,
    check_recipients_in_graph,
    check_if_org_in_graph,
    build_received_event_context,
    build_email_message_context
)
from server.application.schemas.webhooks.models import (
    EmailMessage,
    DuplicateMessageResponse
)
from server.config.database import (
    CacheDatabase,
    CacheValueType
)
from server.models.relational.conversations.conversation_thread import ConversationThread
from server.application.services.webhooks.delegation_utils import retrieve_active_delegation
from server.application.services.webhooks.agentmail_approval import resume_agentmail_approval
from server.application.services.webhooks.event_log import log_mail
from server.application.services.calendar.google_calendar import calendar_tool_arguments
from server.models.relational.agent.agent_address import (
    AgentAddress,
    AddressState
)
from server.models.relational.users.user import Users
from server.application.schemas.webhooks.enums import WebhookEvents
from server.models.relational.policies.email.accepting_policy import EmailAcceptingPolicy
from server.models.relational.policies.email.responding_policy import EmailRespondingPolicy
from server.application.agent.triage_agent import (
    TriageAgent,
    AgentType
)
from server.application.agent.reasoning_agent import (
    AgentMessage, 
    ReasoningAgent, 
    MessageType
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from typing import Annotated
from agentmail import (
    AgentMail,
    MessageReceivedEvent,
    MessageRejectedEvent
)
import json
from uuid import UUID
from email.utils import parseaddr

"""Router for the AgentMail webhooks"""
agentmail_webhook_router = APIRouter(prefix='/webhook/AgentMail', 
                                     tags=['Router for the email channel webhooks.'])

"""Route for recieved webhook event -> AgentMail"""
@agentmail_webhook_router.post('/recieved', response_model=DuplicateMessageResponse)
async def agent_mail_recieved(
    message_response:Annotated[MessageReceivedEvent| EmailMessage | None, Depends(validate_agent_mail_recived_webhook)],
    session_db:Annotated[AsyncSession, Depends(get_relational_database)],
    cache_db:Annotated[CacheDatabase, Depends(get_cache_db)],
    agent_mail_client:Annotated[AgentMail, Depends(get_agentmail_client)],
    triage_agent:Annotated[TriageAgent, Depends(get_triage_agent)],
    reasoning_agent:Annotated[ReasoningAgent, Depends(retrieve_reasoning_agent)],
    skills_dict:Annotated[dict, Depends(get_agent_skills)]
):
    #check if event was already sent 
    if not message_response:
        log_mail('mail.inbound.skipped', provider='agentmail', reason='duplicate_or_unsupported')
        return DuplicateMessageResponse(
            response='This email event has already been processed.'
        )

    message = message_response.message if isinstance(message_response, MessageReceivedEvent) else message_response
    log_mail('mail.inbound.received', provider='agentmail', thread_id=message.thread_id)

    #getting agent inbox
    try:
        #inbox id to retrieve agents inbox
        if isinstance(message_response, EmailMessage):
            inbox_id = message_response.inbox_id
        else:
            inbox_id = message_response.message.inbox_id

        #getting agent's inbox
        agent_inbox = agent_mail_client.inboxes.get(
            inbox_id=inbox_id
        )
    except Exception:
        raise HTTPException(
            status_code=400,
            detail='Unable to retrieve the AgentMail inbox for this event.'
        )

    #getting the users instructions 
    try:
        user_id_str = agent_inbox.metadata.get('user_id')
        user_id = UUID(user_id_str)

        #querying the agent address
        agent_address_query = await session_db.execute(select(AgentAddress).where(and_(
            AgentAddress.agent_inbox_id == agent_inbox.inbox_id,
            AgentAddress.user_id == user_id,
            AgentAddress.address_state == AddressState.ACTIVE.value
        )))
        agent_address = agent_address_query.scalar_one_or_none()

        if agent_address is None:
            log_mail('mail.inbound.blocked', failed=True, provider='agentmail',
                     thread_id=message.thread_id, user_id=user_id, reason='no_active_agent_address')
            raise LookupError('No active agent address is configured for this inbox.')

        #check if address was queried 
        if agent_address:
            accepting_policy_query = await session_db.execute(select(EmailAcceptingPolicy).where(and_(
                EmailAcceptingPolicy.agent_address_id == agent_address.id,
                EmailAcceptingPolicy.policy_address == agent_address.agent_inbox_id
            )))
            accepting_policy = accepting_policy_query.scalar_one_or_none()

            #check if policy was found 
            if not accepting_policy:
                log_mail('mail.inbound.blocked', failed=True, provider='agentmail',
                         thread_id=message.thread_id, user_id=user_id, reason='no_accepting_policy')
                raise Exception('No accepting policy is configured for this agent address.')
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail='The AgentMail inbox has an invalid user ID.'
        )
    except Exception:
        raise HTTPException(
            status_code=500, 
            detail='Unable to load the agent address and accepting policy.'
        )

    #handling owner approval replies before interpreting them as outside correspondence
    if message.thread_id and message.message_id:
        approval_result = await resume_agentmail_approval(
            message, agent_address, session_db, cache_db, agent_mail_client, reasoning_agent
        )
        if approval_result:
            log_mail('mail.inbound.approval', provider='agentmail', thread_id=message.thread_id, outcome=approval_result)
            await cache_db.insert(
                key=cache_key_recieved(message.message_id),
                value=json.dumps({'response':approval_result}),
                value_type=CacheValueType.WEBHOOK_EVENT
            )
            return DuplicateMessageResponse(response=approval_result)

    #building up the message for the context agent
    if isinstance(message_response, MessageReceivedEvent):
        current_email, context_message = await build_received_event_context(
            message_response=message_response,
            agent_mail_client=agent_mail_client,
            policy_instructions=accepting_policy.instructions,
            session_db=session_db,
            user_id=user_id,
            agent_address_id=agent_address.id
        )

    #if email message was passed
    else:
        current_email, context_message = await build_email_message_context(
            message=message_response,
            agent_mail_client=agent_mail_client,
            policy_instructions=accepting_policy.instructions,
            session_db=session_db,
            user_id=user_id,
            agent_address_id=agent_address.id
        )

    #running the context and reasoning agents
    try:
        scheduling_tools = await calendar_tool_arguments(session_db, user_id, current_email['thread_id'])
        if scheduling_tools:
            context_message = context_message.model_copy(update={'calendar_connected':True})
        agent_context = await triage_agent.create_run_context_agent(
            message=context_message,
            agent_type=AgentType.CONTEXT,
            skills_dict=skills_dict
        )
        conversation_context = agent_context.conversation_context
        if not conversation_context:
            raise Exception('The Context Agent did not return conversation context.')

        #using the verified envelope for the graph and the reply tools
        sender_address = parseaddr(current_email.get('from_') or '')[1]
        if not sender_address:
            raise HTTPException(status_code=400, detail='The AgentMail sender address is required.')

        address_node = await check_if_address_in_graph(
            contact_address=sender_address,
            user_address=agent_address.agent_inbox_id
        )
        await check_recipients_in_graph(
            recipients=current_email['to'],
            user_address=agent_address.agent_inbox_id,
            sender_address=sender_address
        )

        #checks if org is in graph 
        if conversation_context.organization:
            await check_if_org_in_graph(
                organization_address=sender_address,
                address_node=address_node,
                user_address=agent_address.agent_inbox_id
            )

        responding_policy_query = await session_db.execute(select(EmailRespondingPolicy).where(and_(
            EmailRespondingPolicy.agent_id_address == agent_address.id,
            EmailRespondingPolicy.user_id == user_id
        )))
        responding_policy = responding_policy_query.scalar_one_or_none()

        #check if policy was queried 
        if not responding_policy:
            log_mail('mail.inbound.blocked', failed=True, provider='agentmail',
                     thread_id=current_email['thread_id'], user_id=user_id, reason='no_responding_policy')
            raise Exception('No responding policy is configured for this agent address.')

        log_mail('mail.inbound.triaged', provider='agentmail', thread_id=current_email['thread_id'],
                 response_needed=conversation_context.response_needed, confirmation=conversation_context.confirmation)
        if conversation_context.response_needed or conversation_context.confirmation:
            #AgentMail uses the standing policy and any active objective for this thread
            thread_query = await session_db.execute(select(ConversationThread).where(
                ConversationThread.thread_id == current_email['thread_id'],
                ConversationThread.user_id == user_id,
                ConversationThread.agent_address_id == agent_address.id
            ))
            conversation_thread = thread_query.scalar_one_or_none()
            objective = await retrieve_active_delegation(
                session_db, conversation_thread, allow_ticket=False
            ) if conversation_thread else None

            #binding the conversation and keeping confirmation ahead of any reply
            conversation_context = conversation_context.model_copy(update={
                'thread_id':current_email['thread_id'],
                'user_channel':agent_address.agent_inbox_id,
                'other_channel':sender_address
            })
            tool_arguments = {}
            if not conversation_context.confirmation:
                tool_arguments.update(scheduling_tools)
                tool_arguments['reply_to_agentmail_email'] = {
                    'context':conversation_context,
                    'source':context_message,
                    'user_id':user_id,
                    'message_id':current_email['message_id'],
                    'agent_mail_inbox_id':agent_address.agent_inbox_id
                }
                if objective:
                    tool_arguments['complete_agentmail_email'] = {
                        'thread_id':conversation_thread.thread_id,
                        'delegation':objective
                    }

            user_query = await session_db.execute(select(Users.email).where(Users.id == user_id))
            user_email = user_query.scalar_one_or_none()
            if user_email:
                tool_arguments['intervene_email'] = {
                    'context':conversation_context,
                    'user_id':user_id,
                    'user_address':user_email,
                    'agent_address':agent_address.agent_inbox_id,
                    'via_agentmail':True,
                    'source':context_message,
                    'message_id':current_email['message_id']
                }

            agent_message = AgentMessage(
                message_type=MessageType.CONTEXT,
                policy_instructions=responding_policy.instructions,
                context_message=conversation_context,
                ticket_object=None,
            )
            await reasoning_agent.run_agent(
                delegation=objective.instructions if objective else None,
                agent_message=agent_message,
                tool_arguments=tool_arguments
            )

        #storing message id in cache 
        cache_key = cache_key_recieved(
            message_id=current_email['message_id']
        )
        await cache_db.insert(
            key=cache_key, 
            value=json.dumps(current_email),
            value_type=CacheValueType.WEBHOOK_EVENT
        )
        return DuplicateMessageResponse(response='AgentMail message processed.')
    except HTTPException:
        raise
    except Exception as error:
        log_mail('mail.inbound.failed', failed=True, provider='agentmail',
                 thread_id=current_email.get('thread_id'), error=type(error).__name__)
        raise HTTPException(
            status_code=500,
            detail='Unable to process the incoming AgentMail message.'
        )

"""Route for the rejected webhook event"""
@agentmail_webhook_router.post('/events')
async def agentmail_webhook_events(
    message_response:Annotated[MessageRejectedEvent | None, Depends(validate_agent_mail_events)],
    cache_db:Annotated[CacheDatabase, Depends(get_cache_db)]
):
    #check if the message was already sent 
    if not message_response:
        log_mail('mail.delivery.skipped', provider='agentmail', reason='duplicate_or_unsupported')
        return DuplicateMessageResponse(
            response='This AgentMail delivery event was already processed or does not require handling.'
        )

    #check instance of object
    if isinstance(message_response, MessageRejectedEvent):
        log_mail('mail.delivery.failed', failed=True, provider='agentmail', provider_event='message.rejected',
                 event_id=message_response.event_id)
        cache_key = cache_key_events(
            event_type=WebhookEvents.REJECTED,
            event_id=message_response.event_id
        )
        await cache_db.insert(
            key=cache_key,
            value=json.dumps(
                {
                    'message_id':message_response.reject.message_id,
                    'reason':message_response.reject.reason
                }
            ),
            value_type=CacheValueType.WEBHOOK_EVENT
        )

        return DuplicateMessageResponse(response='AgentMail rejection recorded.')
