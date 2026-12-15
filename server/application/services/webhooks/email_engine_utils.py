#Service file for the email engine dependencies/helpers 
from fastapi.exceptions import HTTPException
from fastapi.requests import Request
from fastapi import Depends, Header
from aiohttp import ClientError, ClientSession
from server.application.agent.tools.definitions.email.initiate_email import save_sent_objective
from server.models.relational.channels.email.user_email import UserEmail
from sqlalchemy import select
from server.application.agent.triage_agent import PendingTicket
from server.models.document.conversations.conversation_thread import ThreadMessage
from server.dependency.dependencies import (
    get_cache_db,
    get_email_engine_private_key
)
from typing import Annotated
from uuid import UUID, uuid4
from datetime import datetime, timezone
from urllib.parse import quote
from base64 import urlsafe_b64encode
from server.config.database import CacheDatabase, CacheValueType
import hmac 
import hashlib
import json

"""Helper functions -> prepares incoming EmailEngine messages"""
#helper -> returns the cache key for the user's undelegated emails
def email_cache_key(user_id:UUID) -> str:
    return f'email:cache:{user_id}'

#helper -> scopes pending ticket information to both the ticket and its owner
def ticket_info_cache_key(ticket_id:UUID, user_id:UUID) -> str:
    return f'ticket:inforation:{ticket_id}:{user_id}'

#helper -> returns the key for the original email behind a pending ticket
def ticket_email_cache_key(ticket_id:UUID, user_id:UUID) -> str:
    return f'ticket:email:{ticket_id}:{user_id}'

#Worker -> caches the list entry, triage preview, and original email separately
async def cache_pending_ticket(cache_db:CacheDatabase,
                               user_id:UUID,
                               account_id:str,
                               ticket:PendingTicket,
                               current_email:dict):
    ticket_id = uuid4()
    info_key = ticket_info_cache_key(ticket_id, user_id)
    pending_ticket = {
        'id':str(ticket_id),
        'name':ticket.name,
        'created_at':datetime.now(timezone.utc).isoformat(),
        'info_key':info_key
    }

    #keeping only the email fields needed to display or reply later
    email_details = {
        key:current_email.get(key)
        for key in ('thread_id', 'message_id', 'internet_message_id', 'sent_at', 'subject', 'text', 'from', 'to')
    }
    email_details['account_id'] = account_id
    await cache_db.insert(
        key=ticket_email_cache_key(ticket_id, user_id),
        value=json.dumps(email_details),
        value_type=CacheValueType.PENDING_EMAIL
    )

    #saving the triage preview before the list points to it
    await cache_db.insert(
        key=info_key,
        value=json.dumps({'id':str(ticket_id), **ticket.model_dump()}),
        value_type=CacheValueType.PENDING_EMAIL
    )
    await cache_db.insert_list_item(
        cache_key=email_cache_key(user_id),
        value=json.dumps(pending_ticket),
        value_type=CacheValueType.PENDING_EMAIL
    )

#helper -> returns the pending entries newest first
async def retrieve_cached_emails(cache_db:CacheDatabase, user_id:UUID) -> list[dict]:
    cached_items = await cache_db.retrieve_list(email_cache_key(user_id))
    emails = [json.loads(item) for item in cached_items]

    def sent_time(email:dict) -> datetime:
        sent_at = email.get('created_at') or email.get('sent_at')
        if isinstance(sent_at, str):
            try:
                parsed = datetime.fromisoformat(sent_at)
                if parsed.tzinfo:
                    return parsed
            except ValueError:
                pass

        #older cached emails may not have a sent time
        return datetime.min.replace(tzinfo=timezone.utc)

    return sorted(emails, key=sent_time, reverse=True)

#helper -> fetches the plain text when the webhook did not include the full body
async def retrieve_email_text(http_client:ClientSession,
                              base_url:str,
                              access_token:str,
                              account_id:str,
                              message_id:str,
                              text_id:str | None) -> str:
    account_url = f"{base_url.rstrip('/')}/v1/account/{quote(account_id, safe='')}"
    if text_id:
        url = f"{account_url}/text/{quote(text_id, safe='')}"
    else:
        url = f"{account_url}/message/{quote(message_id, safe='')}"

    try:
        async with http_client.get(
            url,
            headers={'Authorization':f'Bearer {access_token}'},
            params={'textType':'plain'}
        ) as response:
            response.raise_for_status()
            data = await response.json()
    except (ClientError, TimeoutError, ValueError) as error:
        raise HTTPException(status_code=502, detail='Unable to retrieve the email text from EmailEngine.') from error

    text = (data if text_id else data.get('text')) if isinstance(data, dict) else None
    if not isinstance(text, dict) or not isinstance(text.get('plain'), str) or text.get('hasMore'):
        raise HTTPException(status_code=502, detail='EmailEngine did not return a complete plain-text body.')

    return text['plain']

#helper -> retrieves the saved messages for a SQL conversation thread
async def retrieve_email_thread(conversation_thread_id:UUID,
                                thread_id:str) -> list[dict]:
    messages = await ThreadMessage.find(
        ThreadMessage.conversation_thread_id == conversation_thread_id
    ).sort('created_at').to_list()

    thread_history = []
    for message in messages:
        #older thread documents can contain both sides of an exchange
        if message.incoming_message:
            thread_history.append({
                'thread_id':thread_id,
                'subject':message.subject,
                'from':message.message_from,
                'to':message.message_to,
                'text':message.incoming_message
            })
        if message.replying_message:
            thread_history.append({
                'thread_id':thread_id,
                'subject':message.subject,
                'from':message.message_to if message.incoming_message else message.message_from,
                'to':message.message_from if message.incoming_message else message.message_to,
                'text':message.replying_message
            })

    return thread_history

"""Dependeicies -> injects value into route"""
#validates the email engine webhook request
async def validate_email_engine(request:Request,
                                EMAIL_WEBHOOK_SECRET:Annotated[str, Depends(get_email_engine_private_key)]) -> dict:
    #validates the payload -> hmac sha256
    try:
        signature = request.headers.get('X-EE-Wh-Signature')
        if not signature:
            raise ValueError('The EmailEngine webhook signature is missing.')
        
        #raw payload and secret key
        secret_encoded = EMAIL_WEBHOOK_SECRET.encode('utf-8')
        raw_payload = await request.body() 
        signature_digest = hmac.new(
            key=secret_encoded,
            msg=raw_payload,
            digestmod=hashlib.sha256
        ).digest()
        expected_signature = urlsafe_b64encode(signature_digest).rstrip(b'=').decode('ascii')

        #check signature -> if not match raise error
        if not hmac.compare_digest(
            signature,
            expected_signature
        ):
            raise ValueError('The EmailEngine webhook signature is invalid.')

        #checking that the signed payload is a JSON object
        payload = await request.json()
        if not isinstance(payload, dict):
            raise ValueError('The EmailEngine webhook body must be a JSON object.')

        return payload
    except Exception as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )


def delivery_event_cache_key(event_id:str) -> str:
    return f'emailengine:delivery:{event_id}'


async def validate_email_engine_delivery(
    payload:Annotated[dict, Depends(validate_email_engine)],
    cache_db:Annotated[CacheDatabase, Depends(get_cache_db)],
    event_id:Annotated[str | None, Header(alias='X-EE-Wh-Event-Id')]=None
) -> tuple[dict, str | None] | None:
    if event_id and await cache_db.retrieve(delivery_event_cache_key(event_id)) is not None:
        return None
    return payload, event_id


#Worker -> consumes the pending objective that matches the outbound event
async def finalize_objective_email(request:Request,
                                   cache_db:CacheDatabase,
                                   account_id:str,
                                   data:dict,
                                   failed:bool):
    message_id = data.get('messageId')
    if not isinstance(message_id, str) or not message_id:
        return

    try:
        address_id = UUID(account_id)
    except ValueError:
        return

    cache_key = f'agent:objective:{address_id}'
    submitted_id = data.get('originalMessageId') or message_id
    for entry in await cache_db.retrieve_list(cache_key):
        pending = json.loads(entry)
        if pending['message_id'] == submitted_id:
            break
    else:
        return

    if failed:
        await cache_db.remove_list_item(cache_key, entry)
        return

    cached = await cache_db.retrieve(pending['payload_key'])
    if not cached:
        raise HTTPException(status_code=409, detail='The pending objective payload is unavailable.')
    objective = json.loads(cached)
    envelope = data.get('envelope')
    sender = envelope.get('from') if isinstance(envelope, dict) else None
    if not isinstance(sender, str) or sender.casefold() != objective['sender'].casefold():
        raise HTTPException(status_code=400, detail='The sent email sender does not match the pending objective.')

    database = request.app.state.relational_database
    async with database.async_session() as session_db, session_db.begin():
        address = await session_db.scalar(select(UserEmail).where(
            UserEmail.id == address_id,
            UserEmail.user_id == UUID(objective['user_id'])
        ))
        if not address or address.email_address.casefold() != sender.casefold():
            raise HTTPException(status_code=404, detail='The connected sending address was not found.')

        await save_sent_objective(
            session_db, objective, message_id, message_id,
            pending['subject'], pending['email_text'],
            pending['progress_summary'], pending['progress_name'],
            connected_email=True
        )

    await cache_db.remove_list_item(cache_key, entry)
