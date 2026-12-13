#File for the worker for the agent to ask the user for confirmation
from server.config.database import InterventionQueues
from server.models.document.conversations.conversation_thread import ThreadMessage
from server.models.graph.channels.emails.email_channel import EmailChannel
from uuid import UUID, uuid4
from datetime import datetime, timezone

"""Defined workers for the agent to queue a user intervention"""
#Worker -> follows the email channel ownership relationship to the user
async def retrieve_intervention_user_id(email_address:str) -> UUID:
    email_channel = await EmailChannel.nodes.get(email_address=email_address)
    owners = await email_channel.user_channel.all()
    if len(owners) != 1:
        raise LookupError('Unable to resolve a single user for the email channel.')

    return UUID(str(owners[0].user_id)) #returns the users unique id

#Worker -> builds the pending intervention for the waiting consumer
async def queue_intervention(intervention_queues:InterventionQueues,
                             user_id:UUID,
                             conversation_thread_id:UUID,
                             thread_id:str,
                             message_to:str,
                             message_from:str,
                             summary:str,
                             confirmation_question:str) -> str:
    #check if summary and confirmation question were passed 
    if not summary.strip() or not confirmation_question.strip():
        raise ValueError('A summary and confirmation question are required.')

    intervention_id = str(uuid4())
    intervention_queue = intervention_queues.get_queue(user_id)
    await intervention_queue.insert({
        'id':intervention_id,
        'conversation_thread_id':str(conversation_thread_id),
        'thread_id':thread_id,
        'message_to':message_to,
        'message_from':message_from,
        'summary':summary,
        'confirmation_question':confirmation_question,
        'created_at':datetime.now(timezone.utc).isoformat(),
        'replied_at':None
    })

    return intervention_id

#Worker -> queues the outcome and the saved exchange that supports it
async def queue_completion(intervention_queues:InterventionQueues,
                           user_id:UUID,
                           conversation_thread_id:UUID,
                           thread_id:str,
                           provider:str,
                           goal:str,
                           summary:str) -> str:
    if not summary.strip():
        raise ValueError('An outcome summary is required to report completion.')

    #retrieving the latest saved email exchange for the conversation
    exchange = await ThreadMessage.find(
        ThreadMessage.conversation_thread_id == conversation_thread_id
    ).sort('-created_at').first_or_none()
    if not exchange:
        raise LookupError('No saved email exchange is available for this completion.')

    completion_id = str(uuid4())
    await intervention_queues.get_queue(user_id).insert({
        'id':completion_id,
        'type':'completion',
        'provider':provider,
        'conversation_thread_id':str(conversation_thread_id),
        'thread_id':thread_id,
        'goal':goal,
        'summary':summary,
        'previous_email':exchange.incoming_message or None,
        'response_email':exchange.replying_message or None,
        'created_at':datetime.now(timezone.utc).isoformat()
    })
    return completion_id
