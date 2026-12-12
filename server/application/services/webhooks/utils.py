"""FastAPI dependencies for incoming AgentMail webhooks."""

from typing import Annotated

from agentmail import (
    AgentMail,
    MessageReceivedEvent,
    MessageDeliveredEvent,
    MessageRejectedEvent,
)
from fastapi import Depends, HTTPException, Request
from pydantic import ValidationError
from redis.exceptions import RedisError
from svix import Webhook, WebhookVerificationError
from server.application.schemas.webhooks.enums import (
    MessageRecievedTypes,
    WebhookEvents
)
from server.application.schemas.webhooks.models import EmailMessage
from server.config.database import CacheDatabase
from server.dependency.dependencies import (
    get_agentmail_client,
    get_cache_db,
    get_agent_mail_access_token
)

"""Helper functions -> designed to do specific task"""
#helper -> returns cache key for recieved event
def cache_key_recieved(event_id:str):
    return f'agentmail:recieved:{event_id}'

#helper -> returns cache key for webhook events 
def cache_key_events(event_type:str,event_id:str):
    return f'agentmail:{event_type}:{event_id}'

#helper -> checks if user address already in graph 
async def check_if_address_in_graph():
    pass

#helper -> check if organization is in graph
async def check_if_org_in_graph():
    pass

"""Dependency functions -> injects value into route"""
#Dependency -> validates the agentmail received event
async def validate_agent_mail_recived_webhook(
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
                extracted_text=inbox_message.extracted_text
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

#Dependency -> validates delivered/rejected events 
async def validate_agent_mail_events(
        request:Request, 
        cache_db:Annotated[CacheDatabase, Depends(get_cache_db)],
        AGENT_MAIL_ACCESS_TOKEN:Annotated[str, Depends(get_agent_mail_access_token)]
) -> MessageDeliveredEvent | MessageRejectedEvent | None:
    try:
        headers = request.headers 
        raw_body = await request.json() #retrieving raw bytes

        #verifying webhook signature -> svix 
        webhook_obj = Webhook(AGENT_MAIL_ACCESS_TOKEN)
        _ = webhook_obj.verify(
            data=raw_body,
            headers=headers
        )

        #Retrieving json data -> request
        json_data = await request.json() #returns python obj
        if not isinstance(json_data, dict):
            raise ValueError('The webhook request body must be a JSON object.')

        #retrieving event type from body
        event_type_str = json_data.get('event_type')
        if not event_type_str:
            raise ValueError('The webhook payload must include an event_type.')

        event_type = WebhookEvents(event_type_str) #casting str -> event enum
        if event_type == WebhookEvents.DELIVERED:
            delivered_message = MessageDeliveredEvent(**json_data) #unpacks payload

            #check if event was already sent 
            cache_key = cache_key_events(
                event_type=delivered_message.event_type,
                event_id=delivered_message.event_id
            )
            if await cache_db.retrieve(
                cache_key=cache_key
            ):
                return None #event was already sent 
            return delivered_message
        
        #if message sent was rejected -> return message 
        elif event_type == WebhookEvents.REJECTED:
            rejected_message = MessageReceivedEvent(**json_data) #unpack payload 

            #check if event was already sent 
            cache_key = cache_key_events(
                event_type=rejected_message.event_type,
                event_id=rejected_message.event_id
            )
            if await cache_db.retrieve(
                cache_key=cache_key
            ):
                return None
            return rejected_message #returns message object 
    except WebhookVerificationError:
        raise HTTPException(
            status_code=400,
            detail='The webhook signature could not be verified.'
        )
    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )
    except RedisError:
        raise HTTPException(
            status_code=400,
            detail='Unable to check whether this webhook was processed.'
        )