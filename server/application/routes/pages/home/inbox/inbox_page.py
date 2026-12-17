"""Inbox requests, recorded decisions, and activity for the signed-in user."""
import logging
from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from server.application.agent.reasoning_agent import AgentMessage, MessageType, ReasoningAgent
from server.application.agent.tools.definitions.email.intervene_user import (
    cached_requests, is_agentmail_intervention, record_intervention_response
)
from server.application.agent.triage_agent import ContextInput, ConversationContext
from server.application.schemas.pages.home.enums import InboxMessageState
from server.application.schemas.pages.inbox.models import InboxActionResponse, InboxEntry, InboxPage, InboxResponseRequest
from server.application.services.auths.utils import authenticate_user_session
from server.application.services.webhooks.event_log import log_mail
from server.application.services.webhooks.delegation_utils import retrieve_active_delegation
from server.config.database import CacheDatabase
from server.dependency.dependencies import get_cache_db, get_relational_database, retrieve_reasoning_agent
from server.models.document.intervene.intervene import Intervene
from server.models.relational.channels.email.user_email import UserEmail
from server.models.relational.conversations.conversation_thread import ConversationThread
from server.models.relational.inbox.inbox_message import InboxMessage
from server.models.relational.policies.email.responding_policy import EmailRespondingPolicy
from server.models.relational.users.user import Users

inbox_page_router = APIRouter(prefix='/inbox', tags=['Inbox'])
logger = logging.getLogger(__name__)
CurrentUser = Annotated[Users, Depends(authenticate_user_session)]
Database = Annotated[AsyncSession, Depends(get_relational_database)]
Cache = Annotated[CacheDatabase, Depends(get_cache_db)]


def cached_entry(item:dict) -> InboxEntry:
    completion = item.get('type') == 'completion'
    return InboxEntry(
        id=item['id'], name=item.get('goal') or ('Delegation completed' if completion else 'Confirmation required'),
        description=item['summary'], type='completion' if completion else 'confirmation',
        status='resolved' if completion else 'pending', created_at=item['created_at'],
        question=item.get('confirmation_question'), conversation_thread_id=item.get('conversation_thread_id'),
        unread=not completion, can_respond=not completion and bool(item.get('resume'))
    )


def resolved_entry(item:Intervene) -> InboxEntry:
    return InboxEntry(
        id=item.id, name='Confirmation request', description=item.summary, type='confirmation',
        status='resolved', created_at=item.created_at, question=item.confirmation_question,
        conversation_thread_id=item.conversation_thread_id, decision=item.decision, response=item.response
    )


def activity_entry(item:InboxMessage) -> InboxEntry:
    return InboxEntry(
        id=item.id, name=item.name, description=item.completion_summary or item.description,
        type=item.message_type.lower(), status='resolved', created_at=item.created_at,
        unread=item.status == InboxMessageState.UNREAD.value
    )


async def inbox_entries(user:Users, session:AsyncSession, cache:CacheDatabase) -> dict[UUID, InboxEntry]:
    thread_ids = (await session.scalars(select(ConversationThread.id).where(
        ConversationThread.user_id == user.id
    ))).all()
    resolved = await Intervene.find({'conversation_thread_id':{'$in':list(thread_ids)}}).to_list() if thread_ids else []
    activities = (await session.scalars(select(InboxMessage).where(InboxMessage.user_id == user.id))).all()
    cached = [cached_entry(item) for _, item in await cached_requests(cache, user.id)
              if not is_agentmail_intervention(item)]
    entries = {entry.id:entry for entry in cached}
    entries.update((item.id, resolved_entry(item)) for item in resolved if item.decision != 'email_reply')
    entries.update((item.id, activity_entry(item)) for item in activities)
    return entries


@inbox_page_router.get('/', response_model=InboxPage)
async def get_inbox(
    user:CurrentUser, session:Database, cache:Cache,
    status:Literal['pending', 'resolved', 'all']='pending',
    offset:Annotated[int, Query(ge=0)]=0, limit:Annotated[int, Query(ge=1, le=50)]=12
) -> InboxPage:
    entries = list((await inbox_entries(user, session, cache)).values())
    pending = [entry for entry in entries if entry.status == 'pending']
    visible = [entry for entry in entries if status == 'all' or entry.status == status]
    visible.sort(key=lambda entry:(entry.created_at.replace(tzinfo=timezone.utc) if not entry.created_at.tzinfo else entry.created_at, str(entry.id)), reverse=True)
    return InboxPage(
        items=visible[offset:offset + limit], pending_count=len(pending),
        confirmation_count=sum(entry.type == 'confirmation' for entry in pending),
        next_offset=offset + limit if offset + limit < len(visible) else None
    )


@inbox_page_router.get('/{message_id}', response_model=InboxEntry)
async def get_inbox_message(message_id:UUID, user:CurrentUser, session:Database, cache:Cache) -> InboxEntry:
    entry = (await inbox_entries(user, session, cache)).get(message_id)
    if not entry:
        raise HTTPException(status_code=404, detail='Inbox message not found.')
    return entry


@inbox_page_router.patch('/{message_id}/read', response_model=InboxActionResponse)
async def mark_inbox_read(message_id:UUID, user:CurrentUser, session:Database) -> InboxActionResponse:
    message = await session.scalar(select(InboxMessage).where(
        InboxMessage.id == message_id, InboxMessage.user_id == user.id
    ).with_for_update())
    if not message:
        raise HTTPException(status_code=404, detail='Inbox activity not found.')
    if message.status != InboxMessageState.READ.value:
        message.status = InboxMessageState.READ.value
        message.read_at = datetime.now(timezone.utc)
        await session.commit()
    return InboxActionResponse(response='Marked as read.')


@inbox_page_router.post('/{message_id}/respond', response_model=InboxActionResponse)
async def respond_to_intervention(
    message_id:UUID, answer:InboxResponseRequest, user:CurrentUser, session:Database, cache:Cache,
    reasoning:Annotated[ReasoningAgent, Depends(retrieve_reasoning_agent)]
) -> InboxActionResponse:
    request = next(((raw, item) for raw, item in await cached_requests(cache, user.id)
                    if item['id'] == str(message_id) and item.get('type') != 'completion'
                    and not is_agentmail_intervention(item)), None)
    if not request:
        raise HTTPException(status_code=404, detail='Pending request not found.')
    raw, item = request
    resume = item.get('resume')
    if not resume:
        raise HTTPException(status_code=409, detail='This earlier request has no saved reply reference.')
    thread = await session.scalar(select(ConversationThread).where(
        ConversationThread.id == UUID(item['conversation_thread_id']), ConversationThread.user_id == user.id
    ))
    if not thread:
        raise HTTPException(status_code=404, detail='The original conversation was not found.')

    reply = f'Decision: {answer.decision}. {answer.instructions}'
    run = await connected_approval_run(session, user.id, thread, resume, item, reply)

    if not await record_intervention_response(cache, user.id, thread, raw, item, answer.decision, answer.instructions):
        raise HTTPException(status_code=409, detail='This request has already been answered.')
    log_mail('mail.approval.answered', channel='client', intervention_id=message_id)
    try:
        await reasoning.run_agent(**run)
    except Exception:
        logger.exception('Reasoning did not finish handling Inbox request %s.', message_id)
        return InboxActionResponse(response='Your response was saved. Wim did not finish processing it.')
    return InboxActionResponse(response='Your response was saved and handed to Wim.')



async def connected_approval_run(session:AsyncSession, user_id:UUID, thread:ConversationThread,
                                 resume:dict, item:dict, reply:str) -> dict:
    if not thread.user_address_id:
        raise HTTPException(status_code=404, detail='The connected conversation was not found.')
    mailbox = await session.scalar(select(UserEmail).where(
        UserEmail.id == thread.user_address_id, UserEmail.user_id == user_id
    ))
    delegation = await retrieve_active_delegation(session, thread, allow_ticket=True)
    policy = await session.scalar(select(EmailRespondingPolicy).where(
        EmailRespondingPolicy.user_id_address == thread.user_address_id, EmailRespondingPolicy.user_id == user_id
    ))
    if not mailbox or not delegation or not policy or str(mailbox.id) != resume['account_id']:
        raise HTTPException(status_code=409, detail='This conversation no longer has an active delegation and responding policy.')

    context = ConversationContext(
        response_needed=True, organization=None, message_summary='The user answered an Inbox request.',
        thread_summary=item['summary'], thread_id=thread.thread_id, actionable=True, confirmation=False,
        requested_actions=[], follow_up=None, follow_up_defined=None, user_channel=mailbox.email_address,
        other_channel=resume['sender']
    )
    source = ContextInput.model_validate(resume['source'])
    return {
        'delegation':delegation.instructions,
        'agent_message':AgentMessage(
            message_type=MessageType.CONTEXT, policy_instructions=policy.instructions,
            context_message=context, ticket_object=None,
            owner_approval={'question':item['confirmation_question'], 'reply':reply}
        ),
        'tool_arguments':{
            'reply_to_email':{'context':context, 'source':source, 'user_id':user_id,
                              'message_id':resume['message_id'], 'email_engine_account_id':str(mailbox.id)},
            'complete_email':{'thread_id':thread.thread_id, 'delegation':delegation}
        }
    }
