import asyncio
import json
from datetime import datetime, timezone
from email.utils import parseaddr
from hashlib import sha256
from uuid import uuid5

from sqlalchemy import select

from server.application.agent.reasoning_agent import AgentMessage, MessageType
from server.application.agent.tools.definitions.email.intervene_user import (
    cached_requests, record_intervention_response
)
from server.application.agent.triage_agent import ContextInput, ConversationContext
from server.application.services.calendar.google_calendar import calendar_tool_arguments
from server.application.services.webhooks.delegation_utils import retrieve_active_delegation
from server.application.services.webhooks.event_log import log_mail
from server.models.relational.conversations.conversation_thread import ConversationThread
from server.models.relational.policies.email.responding_policy import EmailRespondingPolicy
from server.models.relational.users.user import Users


def approval_key(inbox_id:str, thread_id:str) -> str:
    return f'agentmail:approval:{inbox_id}:{thread_id}'


def agentmail_approval_run(conversation, inbox_id:str, policy, delegation,
                           approval:dict, owner_reply:str, identity:str) -> dict:
    context = ConversationContext(
        response_needed=True, organization=None,
        message_summary='The mailbox owner responded to the approval question.',
        thread_summary=approval['summary'], thread_id=conversation.thread_id,
        actionable=True, confirmation=False, requested_actions=[],
        follow_up=None, follow_up_defined=None,
        user_channel=inbox_id, other_channel=approval['sender']
    )
    source = ContextInput.model_validate(approval['source']) if approval.get('source') else ContextInput(
        policy_instructions='', previous_thread=None, current_email=approval['source_email'],
        agent_channel=True
    )
    tools = {
        'reply_to_agentmail_email':{
            'context':context, 'source':source, 'user_id':conversation.user_id,
            'message_id':approval['message_id'], 'agent_mail_inbox_id':inbox_id,
            'idempotency_key':sha256(identity.encode()).hexdigest()
        }
    }
    if delegation:
        tools['complete_agentmail_email'] = {'thread_id':conversation.thread_id, 'delegation':delegation}
    return {
        'delegation':delegation.instructions if delegation else None,
        'agent_message':AgentMessage(
            message_type=MessageType.CONTEXT, policy_instructions=policy.instructions,
            context_message=context, ticket_object=None,
            owner_approval={'question':approval['question'], 'reply':owner_reply}
        ),
        'tool_arguments':tools
    }


async def resume_agentmail_approval(message, agent_address, session_db, cache_db,
                                   agent_mail_client, reasoning_agent) -> str | None:
    inbox_id = agent_address.agent_inbox_id
    key = approval_key(inbox_id, message.thread_id)
    pending = await cache_db.retrieve(key)
    if not pending:
        return None
    approval = json.loads(pending)
    user_id = agent_address.user_id
    owner_email = await session_db.scalar(select(Users.email).where(Users.id == user_id))
    sender = parseaddr(message.from_ or '')[1]
    if not owner_email or sender.casefold() != owner_email.casefold():
        return 'This approval thread only accepts replies from the mailbox owner.'

    #Use the provider's current message and its email authentication verdict.
    verified_reply = await asyncio.to_thread(
        agent_mail_client.inboxes.messages.get, inbox_id=inbox_id, message_id=message.message_id
    )
    verified = verified_reply.model_dump()
    authentication = verified.get('authentication_results') or {}
    if (
        verified_reply.thread_id != message.thread_id
        or parseaddr(verified_reply.from_ or '')[1].casefold() != owner_email.casefold()
        or authentication.get('dmarc') != 'pass'
    ):
        return 'AgentMail could not authenticate the approval reply.'
    if approval_message := approval.get('approval_message_id'):
        reply_to = verified.get('in_reply_to')
        if not isinstance(reply_to, str) or reply_to.strip().strip('<>') != approval_message.strip().strip('<>'):
            return 'The email must directly reply to the original approval request.'
    owner_reply = verified_reply.extracted_text
    if not owner_reply:
        return 'The approval reply did not contain a new plain-text response.'

    conversation = await session_db.scalar(select(ConversationThread).where(
        ConversationThread.thread_id == approval['thread_id'],
        ConversationThread.user_id == user_id,
        ConversationThread.agent_address_id == agent_address.id,
        ConversationThread.user_address_id.is_(None)
    ))
    delegation = await retrieve_active_delegation(
        session_db, conversation, allow_ticket=True
    ) if conversation else None
    if not conversation or ((conversation.objective_id or conversation.ticket_id) and not delegation):
        return 'The original delegation is no longer active.'

    policy = await session_db.scalar(select(EmailRespondingPolicy).where(
        EmailRespondingPolicy.agent_id_address == agent_address.id,
        EmailRespondingPolicy.user_id == user_id
    ))
    if not policy:
        return 'The original conversation has no responding policy.'

    intervention_id = approval.get('intervention_id')
    item = approval.get('intervention')
    raw = None
    if item:
        if item['conversation_thread_id'] != str(conversation.id) or item['message_to'].casefold() != owner_email.casefold():
            return 'The approval request does not match this owner and conversation.'
    elif intervention_id:
        requests = await cached_requests(cache_db, user_id)
        request = next(((raw, entry) for raw, entry in requests if entry['id'] == intervention_id), None)
        if not request:
            return 'This approval request has already been answered or has expired.'
        raw, item = request
    else:
        intervention_id = str(uuid5(conversation.id, key))
        item = {'id':intervention_id, 'summary':approval['summary'], 'confirmation_question':approval['question'],
                'message_to':owner_email, 'message_from':inbox_id, 'created_at':datetime.now(timezone.utc).isoformat()}

    run = agentmail_approval_run(conversation, inbox_id, policy, delegation,
                                 approval, owner_reply, intervention_id)
    run['tool_arguments'].update(await calendar_tool_arguments(session_db, user_id, conversation.thread_id))
    if not await record_intervention_response(cache_db, user_id, conversation, raw, item, 'email_reply', owner_reply):
        return 'This approval request has already been answered.'
    log_mail('mail.approval.answered', channel='email', intervention_id=intervention_id)
    await reasoning_agent.run_agent(**run)
    return 'AgentMail approval reply processed.'
