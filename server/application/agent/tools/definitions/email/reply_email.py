#File for the series of workers for the agent to reply to email 
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select 
from aiohttp import ClientSession
from agentmail import AgentMail
import asyncio
from server.models.document.conversations.conversation_thread import ThreadMessage
from server.models.relational.conversations.conversation_thread import (
    ConversationThread
)
from server.application.services.agent.utils import send_email
from uuid import UUID
from datetime import datetime, timezone
import json

"""Defined tools for the agent to reply to email"""
#Worker -> scopes a provisional thread identifier to its connected mailbox
def ticket_email_thread_key(account_id:UUID | str, message_id:str) -> str:
    return f'ticket-email:{account_id}:{message_id}'

#Worker for the agent to retrieve conversation id 
async def retrieve_conversation_object_id(session_db:AsyncSession, thread_id:str, user_id:UUID):
    #database query -> find the thread for the delegating user
    conversation_thread_query = await session_db.execute(select(ConversationThread).where(
        ConversationThread.thread_id == thread_id,
        ConversationThread.user_id == user_id
    ))
    conversation_thread = conversation_thread_query.scalar_one_or_none()

    #check if conversation object was found
    if not conversation_thread:
        raise LookupError('Unable to find the conversation thread for this user.')

    return json.dumps(
        {
            'conversation_thread_id':str(conversation_thread.id)
        }
    )

#Worker -> replies to the sender of the original email
async def send_reply_email(base_url:str,
                           account_id:str,
                           access_token:str,
                           message_id:str,
                           reply_text:str,
                           http_client:ClientSession):
    if not message_id.strip():
        raise ValueError('The original EmailEngine message ID is required to reply.')
    if not reply_text.strip():
        raise ValueError('Reply text is required.')

    #EmailEngine uses the original message to resolve the recipient
    return await send_email(
        base_url=base_url,
        account_id=account_id,
        access_token=access_token,
        text=reply_text,
        http_client=http_client,
        reply_to_message_id=message_id
    )

#Worker -> replies from the agent's AgentMail inbox
async def send_agentmail_reply(agent_mail_client:AgentMail,
                               inbox_id:str,
                               message_id:str,
                               reply_text:str,
                               idempotency_key:str | None=None):
    if not message_id.strip():
        raise ValueError('The original AgentMail message ID is required to reply.')
    if not reply_text.strip():
        raise ValueError('Reply text is required.')

    #AgentMail uses the original message to keep the reply in the same thread
    return await asyncio.to_thread(
        agent_mail_client.inboxes.messages.reply,
        inbox_id=inbox_id,
        message_id=message_id,
        text=reply_text,
        **({'idempotency_key':idempotency_key} if idempotency_key else {})
    )

#Worker -> creates thread message document 
async def create_thread_document(users:dict[str, str], messages:dict[str, str], conversational_id:str):
    #casting id -> UUID
    try:
        conversation_thread_id = UUID(conversational_id)
    except Exception as error:
        raise error

    #creating thread object 
    try:
        new_thread_message = ThreadMessage(
            conversation_thread_id=conversation_thread_id,
            incoming_message=messages.get('incoming'),
            replying_message=messages.get('replying'),
            message_from=users.get('user_contact'),
            message_to=users.get('user'),
            created_at=datetime.now(timezone.utc)
        )
        await new_thread_message.insert() #inserting document -> collection
    except Exception as error:
        raise error

    #returns the message -> user address 
    return json.dumps(
        {
            'users':{
                'user':users.get('user'),
                'user_contact':users.get('user_contact')
            },
            'email_message':messages.get('replying')
        }
    )
