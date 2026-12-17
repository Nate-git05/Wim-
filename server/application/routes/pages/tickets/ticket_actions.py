#File for the routes for delegating or declining a pending ticket
import json
import logging
from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException
from redis.exceptions import RedisError
from server.application.agent.reasoning_agent import AgentMessage, MessageType, ReasoningAgent
from server.application.agent.tools.definitions.email.reply_email import ticket_email_thread_key
from server.application.agent.triage_agent import ContextInput, ConversationContext
from server.application.routes.pages.tickets.get_tickets import tickets_page_router
from server.application.schemas.pages.tickets.models import (
    CancelTicketResponse, DelegateTicketRequest, DelegateTicketResponse
)
from server.application.services.auths.utils import authenticate_user_session
from server.application.services.pages.utils import cached_email_contact
from server.application.services.webhooks.email_engine_utils import (
    email_cache_key, ticket_email_cache_key, ticket_info_cache_key
)
from server.config.database import CacheDatabase, CacheValueType
from server.dependency.dependencies import (
    get_cache_db, get_relational_database, retrieve_reasoning_agent
)
from server.models.relational.agent.agent_address import AddressState, AgentAddress
from server.models.relational.channels.email.user_email import UserEmail
from server.models.relational.conversations.conversation_thread import ConversationThread
from server.models.relational.delegations.tickets import Ticket
from server.models.relational.policies.email.responding_policy import EmailRespondingPolicy
from server.models.relational.users.user import Users
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

"""Post route for delegating a ticket to the reasoning agent"""
@tickets_page_router.post('/{ticket_id}/delegate', response_model=DelegateTicketResponse)
async def delegate_ticket(ticket_id:str,
                          delegation:DelegateTicketRequest,
                          user:Annotated[Users, Depends(authenticate_user_session)],
                          cache_db:Annotated[CacheDatabase, Depends(get_cache_db)],
                          session_db:Annotated[AsyncSession, Depends(get_relational_database)],
                          reasoning_agent:Annotated[ReasoningAgent, Depends(retrieve_reasoning_agent)]):
    try:
        cached_id = UUID(ticket_id.split(':')[2])
    except (IndexError, ValueError) as error:
        raise HTTPException(status_code=404, detail='Pending ticket not found.') from error
    if ticket_id != ticket_info_cache_key(cached_id, user.id):
        raise HTTPException(status_code=404, detail='Pending ticket not found.')

    cache_key = email_cache_key(user.id)
    try:
        for raw_ticket in await cache_db.retrieve_list(cache_key):
            try:
                ticket_entry = json.loads(raw_ticket)
            except (TypeError, ValueError):
                continue
            if isinstance(ticket_entry, dict) and ticket_entry.get('info_key') == ticket_id:
                break
        else:
            raise HTTPException(status_code=404, detail='Pending ticket not found.')
        raw_info = await cache_db.retrieve(ticket_id)
        raw_email = await cache_db.retrieve(ticket_email_cache_key(cached_id, user.id))
    except RedisError as error:
        raise HTTPException(status_code=503, detail='Unable to access pending tickets right now.') from error

    try:
        info = json.loads(raw_info) if raw_info else None
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=404, detail='Pending ticket information not found.') from error
    if not isinstance(info, dict) or not all(
        isinstance(info.get(field), str) and info[field].strip() for field in ('name', 'summary')
    ):
        raise HTTPException(status_code=404, detail='Pending ticket information not found.')

    try:
        email = json.loads(raw_email) if raw_email else None
        if not isinstance(email, dict) or not isinstance(email.get('account_id'), str):
            raise ValueError('Missing cached email or mailbox.')
        account_id = UUID(email['account_id'])
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=404, detail='Pending ticket email not found.') from error

    sender = cached_email_contact(email.get('from'))
    thread_id = email.get('thread_id')
    message_id = email.get('message_id')
    if not sender or not isinstance(message_id, str) or not message_id.strip():
        raise HTTPException(status_code=409, detail='The cached email is missing its sender or message ID.')
    if not thread_id:
        thread_id = ticket_email_thread_key(account_id, email.get('internet_message_id') or message_id)

    #claiming the exact list entry before doing any work that can delegate it
    try:
        if not await cache_db.remove_list_item(cache_key, raw_ticket):
            raise HTTPException(status_code=404, detail='Pending ticket not found.')
    except RedisError as error:
        raise HTTPException(status_code=503, detail='Unable to access pending tickets right now.') from error

    try:
        #locking the mailbox while checking and assigning the conversation
        mailbox = await session_db.scalar(select(UserEmail).where(
            UserEmail.id == account_id, UserEmail.user_id == user.id
        ).with_for_update())
        if not mailbox:
            raise HTTPException(status_code=404, detail='The connected mailbox was not found.')
        policy = await session_db.scalar(select(EmailRespondingPolicy).where(
            EmailRespondingPolicy.user_id == user.id,
            EmailRespondingPolicy.user_id_address == mailbox.id
        ))
        if not policy:
            raise HTTPException(status_code=409, detail='The connected mailbox needs a responding policy.')

        thread = await session_db.scalar(select(ConversationThread).where(
            ConversationThread.thread_id == thread_id,
            ConversationThread.user_id == user.id,
            ConversationThread.user_address_id == mailbox.id
        ).with_for_update())
        if thread and (thread.ticket_id or thread.objective_id):
            raise HTTPException(status_code=409, detail='This conversation already has a delegation.')

        agent_address = await session_db.scalar(select(AgentAddress).where(
            AgentAddress.user_id == user.id,
            AgentAddress.address_state == AddressState.ACTIVE.value
        ))
        if not thread and not agent_address:
            raise HTTPException(status_code=409, detail='An active agent address is required for the conversation.')

        saved_ticket = Ticket(
            id=cached_id,
            name=info['name'],
            description=info['summary'],
            objective=delegation.instructions,
            instructions=delegation.instructions,
            check_ins=delegation.check_ins,
            user=mailbox.email_address,
            user_contact=sender.address,
            user_id=user.id,
            user_address_id=mailbox.id,
            assigned_at=datetime.now(timezone.utc)
        )
        session_db.add(saved_ticket)
        await session_db.flush()
        if not thread:
            thread = ConversationThread(
                thread_id=thread_id,
                user_id=user.id,
                user_address_id=mailbox.id,
                agent_address_id=agent_address.id,
                created_at=saved_ticket.assigned_at
            )
            session_db.add(thread)
        thread.ticket_id = saved_ticket.id
        await session_db.commit()
    except Exception:
        await session_db.rollback()
        try:
            await cache_db.insert_list_item(cache_key, raw_ticket, CacheValueType.PENDING_EMAIL)
        except RedisError:
            logger.exception('Unable to restore pending ticket %s after rollback.', cached_id)
        raise

    original_email = {key:email.get(key) for key in ('subject', 'text', 'sent_at', 'from', 'to')}
    context = ConversationContext(
        response_needed=True, organization=None, message_summary=saved_ticket.description,
        thread_summary=None, thread_id=thread_id, actionable=True, confirmation=False,
        requested_actions=[], follow_up=None, follow_up_defined=None,
        user_channel=saved_ticket.user, other_channel=saved_ticket.user_contact
    )
    tool_arguments = {
        'reply_to_email': {
            'context':context,
            'source':ContextInput(
                policy_instructions=policy.instructions, previous_thread=None,
                current_email=json.dumps(original_email), agent_channel=False
            ),
            'user_id':user.id,
            'message_id':message_id,
            'email_engine_account_id':str(account_id)
        },
        'complete_email': {'thread_id':thread_id, 'delegation':saved_ticket}
    }
    if agent_address and agent_address.agent_inbox_id:
        tool_arguments['intervene_email'] = {
            'context':context, 'user_id':user.id, 'user_address':saved_ticket.user,
            'agent_address':agent_address.agent_inbox_id,
            'source':tool_arguments['reply_to_email']['source'],
            'message_id':message_id,
            'email_engine_account_id':str(account_id)
        }

    message = AgentMessage(
        message_type=MessageType.TICKET, policy_instructions=policy.instructions,
        context_message=None, ticket_object=saved_ticket, ticket_email=original_email
    )
    try:
        await reasoning_agent.run_agent(
            delegation=saved_ticket.instructions, agent_message=message, tool_arguments=tool_arguments
        )
    except Exception:
        logger.exception('Reasoning Agent failed to finish delegated ticket %s.', cached_id)
        return DelegateTicketResponse(ticket_id=str(cached_id), response='Ticket saved, but the agent did not finish.')

    return DelegateTicketResponse(ticket_id=str(cached_id), response='Ticket delegated.')

"""Delete route for declining a pending ticket"""
@tickets_page_router.delete('/{ticket_id}', response_model=CancelTicketResponse)
async def decline_ticket(ticket_id:str,
                         user:Annotated[Users, Depends(authenticate_user_session)],
                         cache_db:Annotated[CacheDatabase, Depends(get_cache_db)]):
    cache_key = email_cache_key(user.id)
    try:
        pending_tickets = await cache_db.retrieve_list(cache_key)
        for raw_ticket in pending_tickets:
            try:
                ticket = json.loads(raw_ticket)
            except (TypeError, ValueError):
                continue
            if isinstance(ticket, dict) and ticket.get('info_key') == ticket_id:
                if await cache_db.remove_list_item(cache_key, raw_ticket):
                    return CancelTicketResponse(response='Pending ticket declined.')
                break
    except RedisError as error:
        raise HTTPException(status_code=503, detail='Unable to access pending tickets right now.') from error

    raise HTTPException(status_code=404, detail='Pending ticket not found.')
