"""FastAPI dependencies for incoming AgentMail webhooks."""

from typing import Annotated

from agentmail import AgentMail, MessageReceivedEvent
from fastapi import Depends, HTTPException, Request
from pydantic import ValidationError
from redis.exceptions import RedisError
from svix import Webhook, WebhookVerificationError
from server.application.schemas.webhooks.enums import MessageRecievedTypes
from server.application.schemas.webhooks.models import EmailMessage
from server.config.database import CacheDatabase
from server.dependency.dependencies import (
    get_agentmail_client,
    get_cache_db,
    get_agent_mail_access_token
)

"""Dependency functions -> injects value into route"""
async def validate_agent_mail_webhook(
    request: Request,
    agent_mail_client: Annotated[AgentMail, Depends(get_agentmail_client)],
    cache_db: Annotated[CacheDatabase, Depends(get_cache_db)],
    AGENT_MAIL_WEBHOOK_SECRET: Annotated[str, Depends(get_agent_mail_access_token)],
):
    """Validate a received event and skip events already processed."""
    try:
        #svix signs -> and handles webhook signing 
        headers = request.headers
        raw_data = await request.body()

        #verifying webhook
        webhook = Webhook(AGENT_MAIL_WEBHOOK_SECRET)
        webhook.verify(data=raw_data, headers=headers)

        json_data = await request.json() #retrieving json body
        if not isinstance(json_data, dict):
            raise HTTPException(
                status_code=400,
                detail='The webhook request body must be a JSON object.',
            )

        #retrieving the event type from json body
        event_type = json_data.get('event_type')
        if not event_type:
            raise HTTPException(
                status_code=400,
                detail='The webhook payload must include an event_type.',
            )
        if event_type != MessageRecievedTypes.RECIEVED.value:
            return None 

        received_event = MessageReceivedEvent(**json_data) #unpacking event object 

        # The event consumer records this key after processing succeeds.
        cache_key = f'agentmail:processed:{received_event.event_id}'
        cache_data = await cache_db.retrieve(
            cache_key=cache_key
        )
        #check if event was sent again 
        if cache_data:
            return None 

        #check size of the payload 
        if received_event.message.text:
            return received_event #if <= 64 KiB -> returns message body
        else :
            #full agent mail message body 
            inbox_message = agent_mail_client.inboxes.messages.get(
                inbox_id=received_event.message.inbox_id,
                message_id=received_event.message.message_id,
            )

            #returns email message object 
            return EmailMessage(
                event_id=received_event.event_id,
                from_=inbox_message.from_,
                inbox_id=inbox_message.inbox_id,
                message_id=inbox_message.message_id,
                to=inbox_message.to,
                subject=received_event.message.subject,
                text=inbox_message.text,
                html=inbox_message.html,
                extracted_text=inbox_message.extracted_text,
                extracted_html=inbox_message.extracted_html,
            )
    except WebhookVerificationError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except ValidationError:
        raise HTTPException(
            status_code=400,
            detail='The webhook payload does not match the expected format.',
        )
    except RedisError:
        raise HTTPException(
            status_code=503,
            detail='Unable to check whether this webhook was processed.',
        )
