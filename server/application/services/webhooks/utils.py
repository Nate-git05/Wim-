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
from server.application.agent.triage_agent import ContextInput
from server.config.database import CacheDatabase
from server.models.graph.channels.emails.email_channel import EmailChannel
from server.models.relational.agent.agent_address import AgentAddress
from server.models.relational.channels.email.user_email import UserEmail
from server.models.graph.organizations.organization import Organization
from server.dependency.dependencies import (
    get_agentmail_client,
    get_cache_db,
    get_agent_mail_access_token
)
from datetime import datetime, timezone
import asyncio
import json

"""Helper functions -> designed to do specific task"""
#helper -> returns cache key for recieved event
def cache_key_recieved(message_id:str):
    return f'agentmail:recieved:{message_id}'

#helper -> returns cache key for webhook events 
def cache_key_events(event_type:str, event_id:str):
    return f'agentmail:{event_type}:{event_id}'

#helper -> retrieves the thread history and formats the context agent input
async def build_agentmail_context(message,
                                  thread_id:str | None,
                                  agent_mail_client:AgentMail,
                                  policy_instructions:str) -> tuple[dict, ContextInput]:
    if not thread_id or not message.message_id:
        raise HTTPException(status_code=400, detail='The AgentMail message is missing a thread or message ID.')

    thread = await asyncio.to_thread(agent_mail_client.threads.get, thread_id=thread_id)
    thread_history = [
        {
            'thread_id':previous_message.thread_id,
            'from_':previous_message.from_,
            'to':previous_message.to,
            'cc':previous_message.cc,
            'subject':previous_message.subject,
            'message':previous_message.extracted_text or previous_message.text
        }
        for previous_message in thread.messages
        if previous_message.message_id != message.message_id
    ]
    current_email = {
        'thread_id':thread_id,
        'message_id':message.message_id,
        'from_':message.from_,
        'to':message.to,
        'subject':message.subject,
        'message':message.extracted_text or message.text
    }
    context_message = ContextInput(
        policy_instructions=policy_instructions,
        previous_thread=json.dumps(thread_history) if thread_history else None,
        current_email=json.dumps(current_email),
        thread_id=thread_id,
        agent_channel=True
    )
    return current_email, context_message

#Worker -> builds the context for a received webhook message
async def build_received_event_context(message_response:MessageReceivedEvent,
                                       agent_mail_client:AgentMail,
                                       policy_instructions:str) -> tuple[dict, ContextInput]:
    message = message_response.message
    return await build_agentmail_context(
        message=message,
        thread_id=message_response.thread.thread_id,
        agent_mail_client=agent_mail_client,
        policy_instructions=policy_instructions
    )

#Worker -> builds the context for a full email fetched from AgentMail
async def build_email_message_context(message:EmailMessage,
                                       agent_mail_client:AgentMail,
                                       policy_instructions:str) -> tuple[dict, ContextInput]:
    return await build_agentmail_context(
        message=message,
        thread_id=message.thread_id,
        agent_mail_client=agent_mail_client,
        policy_instructions=policy_instructions
    )

#helper -> checks if user address already in graph 
async def check_if_address_in_graph(contact_address:str,
                                    user_address:str) -> EmailChannel:
    try:
        #getting user node in graph 
        address_channel = await EmailChannel.nodes.get_or_none(
            email_address=user_address
        )
        if not address_channel:
            raise Exception('Unable to find the receiving email address in the communication graph.')

        #checks if contact user is in graph
        existing_channel_email = await EmailChannel.nodes.get_or_none(
            email_address=contact_address
        )
        if existing_channel_email:
            return  existing_channel_email # if node exists -> return 

        #create new email channel node 
        new_email_channel = EmailChannel(
            email_address=contact_address,
            validated=False,
            created_at=datetime.now(timezone.utc)
        )
        await new_email_channel.save() #saves node in graph

        #relationship -> user node <-> contact node -> address contacts you
        await new_email_channel.email_contact.connect(address_channel)
        return new_email_channel 
    except Exception as error:
        raise error

#helper -> check if organization is in graph
async def check_if_org_in_graph(organization_address:str,
                                address_node:EmailChannel,
                                user_address:str):
    try:
        address_channel = await EmailChannel.nodes.get_or_none(
            email_address=user_address #address for agents email or connected email
        )
        if not address_channel:
            raise Exception('Unable to link the organization because the receiving email address is missing from the graph.')

        #checking if org is in graph 
        org_domain = organization_address.split('@')[1] #gets the domain of the address
        organizaion_node = await Organization.nodes.get_or_none(
            domain=org_domain
        )

        #check if org exists 
        if organizaion_node:
            return #returns if exists 

        org_name = org_domain.split('.')[0] #name of the org
        new_organization_node = Organization(
            domain=org_domain,
            domain_name=org_name,
            validated=False,
            created_at=datetime.now(timezone.utc)
        )
        await new_organization_node.save()

        #relationship mapping -> contacted and emails under
        await new_organization_node.contacted_emails.connect(address_channel)
        await new_organization_node.organization_emails.connect(address_node)
    except Exception as error:
        raise error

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
        cache_key = f'agentmail:processed:{received_event.message.message_id}'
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
                thread_id=inbox_message.thread_id,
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
