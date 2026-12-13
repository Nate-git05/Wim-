#Service file for the email engine dependencies/helpers 
from fastapi.exceptions import HTTPException
from fastapi.requests import Request
from fastapi import Depends
from aiohttp import ClientError, ClientSession
from server.models.document.conversations.conversation_thread import ThreadMessage
from server.dependency.dependencies import (
    get_email_engine_private_key
)
from typing import Annotated
from uuid import UUID
from datetime import datetime, timezone
from urllib.parse import quote
from base64 import urlsafe_b64encode
from server.config.database import CacheDatabase
import hmac 
import hashlib
import json

"""Helper functions -> prepares incoming EmailEngine messages"""
#helper -> returns the cache key for the user's undelegated emails
def email_cache_key(user_id:UUID) -> str:
    return f'email:cache:{user_id}'

#helper -> returns cached emails newest first by the message's sent time
async def retrieve_cached_emails(cache_db:CacheDatabase, user_id:UUID) -> list[dict]:
    cached_items = await cache_db.retrieve_list(email_cache_key(user_id))
    emails = [json.loads(item) for item in cached_items]

    def sent_time(email:dict) -> datetime:
        sent_at = email.get('sent_at')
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
