#File for the webhook for email engine API
from fastapi.routing import APIRouter
from fastapi.exceptions import HTTPException
from fastapi import Depends, Request
from aiohttp import ClientSession
from server.application.agent.reasoning_agent import AgentMessage, MessageType, ReasoningAgent
from server.application.agent.tools.definitions.email.reply_email import ticket_email_thread_key
from server.application.agent.triage_agent import AgentType, ContextInput, TriageAgent
from server.application.services.webhooks.agentmail_utils import (
    check_if_address_in_graph,
    check_recipients_in_graph,
    check_if_org_in_graph
)
from server.application.services.webhooks.email_engine_utils import (
    validate_email_engine_delivery,
    delivery_event_cache_key,
    cache_pending_ticket,
    finalize_objective_email,
    retrieve_email_thread,
    retrieve_email_text
)
from server.application.schemas.webhooks.enums import EmailEngineWebhookEvents
from server.application.schemas.webhooks.models import EmailEngineWebhookResponse
from server.application.services.webhooks.delegation_utils import retrieve_active_delegation
from server.application.services.webhooks.event_log import log_mail
from server.config.database import CacheDatabase, CacheValueType
from server.dependency.dependencies import (
    get_relational_database,
    get_cache_db,
    get_http_client,
    get_email_engine_info,
    get_agent_skills,
    get_triage_agent,
    retrieve_reasoning_agent
)
from server.models.relational.channels.email.user_email import UserEmail
from server.models.relational.conversations.conversation_thread import ConversationThread
from server.models.relational.delegations.tickets import Ticket
from server.models.relational.agent.agent_address import AgentAddress, AddressState
from server.models.relational.policies.email.accepting_policy import EmailAcceptingPolicy
from server.models.relational.policies.email.responding_policy import EmailRespondingPolicy
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Annotated
from uuid import UUID
import json

"""global router for email engine webhook"""
email_engine_router = APIRouter(prefix='/webhook/EmailEngine')

"""Route for received webhook events -> EmailEngine"""
@email_engine_router.post('/received', response_model=EmailEngineWebhookResponse)
async def email_engine_received_webhook(
    delivery:Annotated[tuple[dict, str | None] | None, Depends(validate_email_engine_delivery)],
    session_db:Annotated[AsyncSession, Depends(get_relational_database)],
    cache_db:Annotated[CacheDatabase, Depends(get_cache_db)],
    http_client:Annotated[ClientSession, Depends(get_http_client)],
    email_engine_info:Annotated[dict, Depends(get_email_engine_info)],
    skills_dict:Annotated[dict, Depends(get_agent_skills)],
    triage_agent:Annotated[TriageAgent, Depends(get_triage_agent)],
    reasoning_agent:Annotated[ReasoningAgent, Depends(retrieve_reasoning_agent)]
):
    if delivery is None:
        log_mail('mail.inbound.skipped', provider='email_engine', reason='duplicate_or_unsupported')
        return EmailEngineWebhookResponse(response='EmailEngine received event already recorded.')

    payload, event_id = delivery
    log_mail('mail.inbound.received', provider='email_engine', event_id=event_id,
             provider_event='messageNew' if payload.get('event') == 'messageNew' else 'other')
    if payload.get('event') == 'messageNew' and not event_id:
        raise HTTPException(status_code=400, detail='The EmailEngine event ID is required.')

    response = await email_engine_received(
        payload, session_db, cache_db, http_client, email_engine_info,
        skills_dict, triage_agent, reasoning_agent
    )
    if event_id and payload.get('event') == 'messageNew':
        await cache_db.insert(
            key=delivery_event_cache_key(event_id),
            value=json.dumps({'event_id':event_id, 'payload':payload}),
            value_type=CacheValueType.WEBHOOK_EVENT
        )
    log_mail('mail.inbound.processed', provider='email_engine', event_id=event_id, outcome=response.response)
    return response


async def email_engine_received(
    payload:dict,
    session_db:AsyncSession,
    cache_db:CacheDatabase,
    http_client:ClientSession,
    email_engine_info:dict,
    skills_dict:dict,
    triage_agent:TriageAgent,
    reasoning_agent:ReasoningAgent
):
    if payload.get('event') != 'messageNew':
        return EmailEngineWebhookResponse(response='EmailEngine event ignored.')

    #checking the EmailEngine message data
    message_data = payload.get('data')
    if not isinstance(message_data, dict):
        raise HTTPException(status_code=400, detail='The EmailEngine message data must be a JSON object.')

    #ignoring copies from other folders and messages already seen by the provider
    folder = message_data.get('messageSpecialUse') or payload.get('specialUse')
    if (folder and folder != '\\Inbox') or (not folder and payload.get('path') != 'INBOX'):
        return EmailEngineWebhookResponse(response='EmailEngine message is outside the inbox.')
    if not message_data.get('seemsLikeNew', True):
        return EmailEngineWebhookResponse(response='EmailEngine message was already seen.')

    message_id = message_data.get('id')
    if not isinstance(message_id, str) or not message_id.strip():
        raise HTTPException(status_code=400, detail='The EmailEngine message ID is required.')

    thread_id = message_data.get('threadId')
    if thread_id is not None and (not isinstance(thread_id, str) or not thread_id.strip()):
        raise HTTPException(status_code=400, detail='The EmailEngine thread ID must be a non-empty string.')

    #EmailEngine account ID -> UUID of the connected email row
    account_id = payload.get('account')
    if not isinstance(account_id, str):
        raise HTTPException(status_code=400, detail='The EmailEngine account ID is required.')

    try:
        user_address_id = UUID(account_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail='The EmailEngine account ID must be a connected email UUID.') from error

    #retrieving the user's connected email address
    user_email_query = await session_db.execute(select(UserEmail).where(
        UserEmail.id == user_address_id
    ))
    user_email = user_email_query.scalar_one_or_none()
    if not user_email:
        raise HTTPException(status_code=404, detail='No connected email address was found for this account.')

    user_address = user_email.email_address
    if not user_address:
        raise HTTPException(status_code=404, detail='The connected account has no email address.')

    #building the incoming email separately from any saved thread history
    message_text = message_data.get('text')
    text_data = message_text if isinstance(message_text, dict) else {}
    current_email = {
        'thread_id':thread_id,
        'message_id':message_id,
        'internet_message_id':message_data.get('messageId'),
        'sent_at':message_data.get('date'),
        'subject':message_data.get('subject'),
        'text_id':text_data.get('id'),
        'text':text_data.get('plain'),
        'from':message_data.get('from'),
        'to':message_data.get('to')
    }

    #checking the sender and recording the email contact in the graph
    sender = current_email['from']
    sender_address = sender.get('address') if isinstance(sender, dict) else None
    if not isinstance(sender_address, str) or not sender_address:
        raise HTTPException(status_code=400, detail='The EmailEngine sender address is required.')
    try:
        address_node = await check_if_address_in_graph(
            contact_address=sender_address,
            user_address=user_address
        )
        await check_recipients_in_graph(
            recipients=current_email['to'],
            user_address=user_address,
            sender_address=sender_address
        )
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(status_code=500, detail='Unable to update the sender in the communication graph.') from error

    #checking for a SQL conversation on this connected address
    conversation_thread = None
    if thread_id:
        thread_query = await session_db.execute(select(ConversationThread).where(
            ConversationThread.thread_id == thread_id,
            ConversationThread.user_id == user_email.user_id,
            ConversationThread.user_address_id == user_email.id
        ))
        conversation_thread = thread_query.scalar_one_or_none()

    #matching replies before EmailEngine supplies a provider thread ID
    reply_to_message_id = message_data.get('inReplyTo')
    if not conversation_thread and isinstance(reply_to_message_id, str) and reply_to_message_id:
        thread_query = await session_db.execute(select(ConversationThread).where(
            ConversationThread.user_id == user_email.user_id,
            ConversationThread.user_address_id == user_email.id,
            or_(
                and_(ConversationThread.thread_id == reply_to_message_id, ConversationThread.objective_id.is_not(None)),
                and_(
                    ConversationThread.thread_id == ticket_email_thread_key(user_email.id, reply_to_message_id),
                    ConversationThread.ticket_id.is_not(None)
                )
            )
        ))
        conversation_thread = thread_query.scalar_one_or_none()
        if conversation_thread and thread_id:
            conversation_thread.thread_id = thread_id
            try:
                await session_db.commit()
            except Exception:
                await session_db.rollback()
                raise

    #loading prior messages from the document database
    thread_history = []
    if conversation_thread:
        thread_id = conversation_thread.thread_id
        thread_history = await retrieve_email_thread(
            conversation_thread_id=conversation_thread.id,
            thread_id=conversation_thread.thread_id
        )

    #loading the accepting policy assigned to the connected address
    accepting_policy_query = await session_db.execute(select(EmailAcceptingPolicy).where(
        EmailAcceptingPolicy.user_id == user_email.user_id,
        EmailAcceptingPolicy.user_address_id == user_email.id
    ))
    accepting_policy = accepting_policy_query.scalar_one_or_none()
    if not accepting_policy:
        return EmailEngineWebhookResponse(response='No accepting policy is configured for this connected address.')

    #getting the complete body only when the webhook did not supply it
    if not isinstance(current_email['text'], str) or text_data.get('hasMore'):
        base_url = email_engine_info.get('email_engine_url')
        access_token = email_engine_info.get('email_engine_access_token')
        if not base_url or not access_token:
            raise HTTPException(status_code=503, detail='EmailEngine text retrieval is not configured.')

        text_id = current_email['text_id']
        current_email['text'] = await retrieve_email_text(
            http_client=http_client,
            base_url=base_url,
            access_token=access_token,
            account_id=account_id,
            message_id=message_id,
            text_id=text_id if isinstance(text_id, str) else None
        )

    current_email_str = json.dumps(current_email)
    context_message = ContextInput(
        policy_instructions=accepting_policy.instructions,
        previous_thread=json.dumps(thread_history) if thread_history else None,
        current_email=current_email_str,
        thread_id=thread_id,
        agent_channel=False
    )
    triage_result = await triage_agent.create_run_context_agent(
        message=context_message,
        agent_type=AgentType.CONTEXT,
        skills_dict=skills_dict
    )
    conversation_context = triage_result.conversation_context
    try:
        if conversation_context and conversation_context.organization:
            #checking the sender's organization even when a reply is unnecessary
            await check_if_org_in_graph(
                organization_address=sender_address,
                address_node=address_node,
                user_address=user_address
            )
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(status_code=500, detail='Unable to update the organization in the communication graph.') from error

    #caching only the pending tickets approved by triage for review
    if not conversation_thread:
        if not triage_result.pending_ticket:
            return EmailEngineWebhookResponse(response='The current email does not qualify as a pending ticket.')

        await cache_pending_ticket(
            cache_db=cache_db,
            user_id=user_email.user_id,
            account_id=account_id,
            ticket=triage_result.pending_ticket,
            current_email=current_email
        )
        return EmailEngineWebhookResponse(response='EmailEngine message cached as a pending ticket.')

    if not conversation_context or not (conversation_context.response_needed or conversation_context.confirmation):
        return EmailEngineWebhookResponse(response='The current email does not require further action.')

    #connected inboxes require an active delegation before reasoning can act
    delegation = await retrieve_active_delegation(session_db, conversation_thread, allow_ticket=True)
    if not delegation:
        return EmailEngineWebhookResponse(response='No active delegation is assigned to this conversation.')

    #getting the responding policy -> reasoning agent
    responding_policy_query = await session_db.execute(select(EmailRespondingPolicy).where(
        EmailRespondingPolicy.user_id == user_email.user_id,
        EmailRespondingPolicy.user_id_address == user_email.id
    ))
    responding_policy = responding_policy_query.scalar_one_or_none()
    if not responding_policy:
        return EmailEngineWebhookResponse(response='No responding policy is configured for this connected address.')

    #using the webhook address details for tool execution
    conversation_context = conversation_context.model_copy(update={
        'thread_id':thread_id,
        'user_channel':user_address,
        'other_channel':sender_address
    })

    #binding only the tools authorized for the current conversation
    tool_arguments = {}
    if not conversation_context.confirmation:
        tool_arguments['reply_to_email'] = {
            'context':conversation_context,
            'source':context_message,
            'user_id':user_email.user_id,
            'message_id':message_id,
            'email_engine_account_id':account_id
        }
        tool_arguments['complete_email'] = {
            'thread_id':conversation_thread.thread_id,
            'delegation':delegation
        }
    agent_address_query = await session_db.execute(select(AgentAddress).where(
        AgentAddress.user_id == user_email.user_id,
        AgentAddress.address_state == AddressState.ACTIVE.value
    ))
    agent_address = agent_address_query.scalar_one_or_none()
    if agent_address and agent_address.agent_inbox_id:
        tool_arguments['intervene_email'] = {
            'context':conversation_context,
            'user_id':user_email.user_id,
            'user_address':user_address,
            'agent_address':agent_address.agent_inbox_id,
            'source':context_message,
            'message_id':message_id,
            'email_engine_account_id':account_id
        }

    agent_message = AgentMessage(
        message_type=MessageType.CONTEXT,
        policy_instructions=responding_policy.instructions,
        context_message=conversation_context,
        ticket_object=delegation if isinstance(delegation, Ticket) else None,
    )
    await reasoning_agent.run_agent(
        delegation=delegation.instructions,
        agent_message=agent_message,
        tool_arguments=tool_arguments
    )
    return EmailEngineWebhookResponse(response='EmailEngine conversation processed.')

"""Route for outbound delivery events -> EmailEngine"""
@email_engine_router.post('/events', response_model=EmailEngineWebhookResponse)
async def email_engine_delivery_events(
    request:Request,
    delivery:Annotated[tuple[dict, str | None] | None, Depends(validate_email_engine_delivery)],
    cache_db:Annotated[CacheDatabase, Depends(get_cache_db)]
):
    if delivery is None:
        log_mail('mail.delivery.skipped', provider='email_engine', reason='duplicate_or_unsupported')
        return EmailEngineWebhookResponse(response='EmailEngine delivery event already recorded.')

    payload, event_id = delivery
    event_type = payload.get('event')
    if event_type not in tuple(EmailEngineWebhookEvents):
        return EmailEngineWebhookResponse(response='EmailEngine event ignored.')

    #checking the event before recording it under its stable delivery ID
    data = payload.get('data')
    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail='The EmailEngine delivery event data must be a JSON object.')
    account_id = payload.get('account')
    if not event_id or not isinstance(account_id, str) or not account_id:
        raise HTTPException(status_code=400, detail='The EmailEngine event ID and account are required.')

    log_mail('mail.delivery', failed=event_type != EmailEngineWebhookEvents.SENT,
             provider='email_engine', provider_event=event_type, event_id=event_id)

    if event_type in (EmailEngineWebhookEvents.SENT, EmailEngineWebhookEvents.FAILED):
        await finalize_objective_email(
            request, cache_db, account_id, data,
            failed=event_type == EmailEngineWebhookEvents.FAILED
        )

    #preserving the provider IDs and keeping failed attempts distinct from terminal failures
    delivery_event = {
        'event_id':event_id,
        'event':event_type,
        'account':account_id,
        'date':payload.get('date'),
        'queue_id':data.get('queueId'),
        'message_id':data.get('messageId'),
        'payload':payload,
        'error':data.get('error'),
        'recipient':data.get('recipient'),
        'response':data.get('response') or data.get('smtpResponse')
    }
    if event_type == EmailEngineWebhookEvents.SENT:
        delivery_event['original_message_id'] = data.get('originalMessageId')

    await cache_db.insert(
        key=delivery_event_cache_key(event_id),
        value=json.dumps(delivery_event),
        value_type=CacheValueType.WEBHOOK_EVENT
    )
    return EmailEngineWebhookResponse(response='EmailEngine delivery event recorded.')
