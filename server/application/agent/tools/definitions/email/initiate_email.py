#File for the series of workers for the agent to initiate an email
from agentmail import AgentMail
from aiohttp import ClientSession
from server.application.services.agent.utils import send_email
from server.models.document.conversations.conversation_thread import ThreadMessage
from server.models.graph.channels.emails.email_channel import EmailChannel
from server.models.graph.conversations.conversation import Conversations
from uuid import UUID, uuid5
from datetime import datetime, timezone
import asyncio

"""Defined workers for the agent to start an email conversation"""
#Worker -> sends a new email from the agent's inbox
async def send_initial_email(agent_mail_client:AgentMail,
                             inbox_id:str,
                             recipient_address:str,
                             subject:str,
                             email_text:str):
    if not all(value.strip() for value in (inbox_id, recipient_address, subject, email_text)):
        raise ValueError('An inbox, recipient, subject, and email text are required.')

    #AgentMail returns the message ID and the new thread ID
    return await asyncio.to_thread(
        agent_mail_client.inboxes.messages.send,
        inbox_id=inbox_id,
        to=recipient_address,
        subject=subject,
        text=email_text
    )

#Worker -> sends a new email from the user's connected inbox
async def send_email_engine_initial_email(base_url:str,
                                          account_id:str,
                                          access_token:str,
                                          recipient_address:str,
                                          subject:str,
                                          email_text:str,
                                          http_client:ClientSession):
    if not all(value.strip() for value in (account_id, recipient_address, subject, email_text)):
        raise ValueError('An account, recipient, subject, and email text are required.')

    #submitting a new message without a reply reference
    return await send_email(
        base_url=base_url,
        account_id=account_id,
        access_token=access_token,
        text=email_text,
        http_client=http_client,
        to=[{'address':recipient_address}],
        subject=subject
    )

#Worker -> creates the conversation and links the existing email channels
async def create_conversation_node(conversation_thread_id:UUID,
                                   sender_address:str,
                                   recipient_address:str,
                                   subject:str):
    #retrieving the email channels already created by the webhook
    sender_channel = await EmailChannel.nodes.get(email_address=sender_address)
    recipient_channel = await EmailChannel.nodes.get(email_address=recipient_address)

    #using the SQL thread ID to reuse the conversation when saving is retried
    conversation, = await Conversations.nodes.bulk_get_or_create(
        {
            'conversation_thread_id':str(conversation_thread_id),
            'conversation_name':subject
        },
        merge_by={'keys':['conversation_thread_id']}
    )

    #connecting both email addresses to the conversation
    await conversation.email_participants.connect(sender_channel)
    await conversation.email_participants.connect(recipient_channel)

    return conversation

#Worker -> stores the first outbound message in the thread
async def create_initial_thread_document(conversation_thread_id:UUID,
                                         message_id:str,
                                         sender_address:str,
                                         recipient_address:str,
                                         email_text:str,
                                         created_at:datetime | None=None):
    if not message_id.strip():
        raise ValueError('The provider message ID is required to save the email.')

    #using the provider message ID to avoid duplicate documents on retry
    thread_message = ThreadMessage(
        id=uuid5(conversation_thread_id, message_id),
        conversation_thread_id=conversation_thread_id,
        incoming_message='', #the first message in the thread is outbound
        replying_message=email_text,
        message_from=sender_address,
        message_to=recipient_address,
        created_at=created_at if created_at is not None else datetime.now(timezone.utc)
    )
    await thread_message.save()

    return thread_message
