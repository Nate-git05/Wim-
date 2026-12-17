#File for the series of workers for the agent to initiate an email
from agentmail import AgentMail
from aiohttp import ClientSession
from server.application.services.agent.utils import send_email
from server.models.document.conversations.conversation_thread import ThreadMessage
from server.models.graph.channels.emails.email_channel import EmailChannel
from server.models.graph.conversations.conversation import Conversations
from server.models.relational.conversations.conversation_thread import ConversationThread
from server.models.relational.delegations.objectives import Objective
from server.models.document.conversations.conversation_progress import ConversationProgress
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID, uuid5
from datetime import datetime, timezone
import asyncio

"""Defined workers for the agent to start an email conversation"""
#Worker -> sends a new email from the agent's inbox
async def send_initial_email(agent_mail_client:AgentMail,
                             inbox_id:str,
                             recipient_address:str | list[str],
                             subject:str,
                             email_text:str,
                             idempotency_key:str | None=None):
    recipients = [recipient_address] if isinstance(recipient_address, str) else recipient_address
    if not recipients or not all(value.strip() for value in (inbox_id, subject, email_text, *recipients)):
        raise ValueError('An inbox, recipient, subject, and email text are required.')

    #AgentMail returns the message ID and the new thread ID
    return await asyncio.to_thread(
        agent_mail_client.inboxes.messages.send,
        inbox_id=inbox_id,
        to=recipient_address,
        subject=subject,
        text=email_text,
        **({'idempotency_key':idempotency_key} if idempotency_key else {})
    )

#Worker -> sends a new email from the user's connected inbox
async def send_email_engine_initial_email(base_url:str,
                                          account_id:str,
                                          access_token:str,
                                          recipient_address:str | list[str],
                                          subject:str,
                                          email_text:str,
                                          http_client:ClientSession,
                                          message_id:str | None=None):
    recipients = [recipient_address] if isinstance(recipient_address, str) else recipient_address
    if not recipients or not all(value.strip() for value in (account_id, subject, email_text, *recipients)):
        raise ValueError('An account, recipient, subject, and email text are required.')

    #submitting a new message without a reply reference
    return await send_email(
        base_url=base_url,
        account_id=account_id,
        access_token=access_token,
        text=email_text,
        http_client=http_client,
        to=[{'address':address} for address in recipients],
        subject=subject,
        message_id=message_id
    )

#Worker -> creates the conversation and links the existing email channels
async def create_conversation_node(conversation_thread_id:UUID,
                                   sender_address:str,
                                   recipient_address:str | list[str],
                                   subject:str):
    #retrieving the email channels already created by the webhook
    sender_channel = await EmailChannel.nodes.get(email_address=sender_address)
    recipients = [recipient_address] if isinstance(recipient_address, str) else recipient_address

    #using the SQL thread ID to reuse the conversation when saving is retried
    conversation, = await Conversations.nodes.bulk_get_or_create(
        {
            'conversation_thread_id':str(conversation_thread_id),
            'conversation_name':subject
        },
        merge_by={'keys':['conversation_thread_id']}
    )

    #connecting the sending address and recipients to the conversation
    await conversation.email_participants.connect(sender_channel)
    for address in recipients:
        recipient_channel = await EmailChannel.nodes.get(email_address=address)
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


#Worker -> persists the objective and its first conversation after the send is accepted
async def save_sent_objective(session_db:AsyncSession,
                              payload:dict,
                              thread_id:str,
                              message_id:str,
                              subject:str,
                              email_text:str,
                              progress_summary:str | None,
                              progress_name:str | None,
                              *,
                              connected_email:bool):
    from server.application.services.pages.utils import check_objective_recipients_in_graph

    objective_id = UUID(payload['id'])
    user_id = UUID(payload['user_id'])
    address_id = UUID(payload['address_id'])
    agent_address_id = UUID(payload['agent_address_id'])
    recipients = payload['recipients']
    await session_db.execute(insert(Objective).values(
        id=objective_id,
        name=payload['name'],
        objective=payload['objective'],
        instructions=payload['instructions'],
        user=payload['sender'],
        contact_user=recipients[0],
        contacts_emails_to=recipients,
        confirmations_lst=payload['required_confirmations'],
        user_id=user_id,
        agent_address_id=None if connected_email else agent_address_id,
        user_address_id=address_id if connected_email else None,
        assigned_at=datetime.fromisoformat(payload['assigned_at'])
    ).on_conflict_do_nothing(index_elements=[Objective.id]))
    await session_db.scalar(select(Objective.id).where(Objective.id == objective_id).with_for_update())

    existing_thread_id = await session_db.scalar(select(ConversationThread.id).where(
        ConversationThread.objective_id == objective_id
    ))
    if existing_thread_id:
        return existing_thread_id

    conversation = ConversationThread(
        id=uuid5(objective_id, message_id),
        thread_id=thread_id,
        user_id=user_id,
        user_address_id=address_id if connected_email else None,
        agent_address_id=agent_address_id,
        objective_id=objective_id,
        created_at=datetime.now(timezone.utc)
    )
    session_db.add(conversation)
    await session_db.flush()

    await check_objective_recipients_in_graph(recipients, payload['sender'])
    await create_initial_thread_document(
        conversation_thread_id=conversation.id,
        message_id=message_id,
        sender_address=payload['sender'],
        recipient_address=', '.join(recipients),
        email_text=email_text
    )
    await create_conversation_node(
        conversation_thread_id=conversation.id,
        sender_address=payload['sender'],
        recipient_address=recipients,
        subject=subject
    )
    if progress_summary:
        progress = ConversationProgress(
            id=uuid5(conversation.id, message_id),
            conversation_thread_id=conversation.id,
            progress=progress_summary,
            name=progress_name or 'Progress update'
        )
        await progress.save()

    return conversation.id
