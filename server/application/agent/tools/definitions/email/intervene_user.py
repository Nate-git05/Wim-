#File for the worker for the agent to ask the user for confirmation
from server.config.database import CacheDatabase, CacheValueType, InterventionQueues
from server.models.document.conversations.conversation_thread import ThreadMessage
from server.models.graph.channels.emails.email_channel import EmailChannel
from server.models.relational.delegations.tickets import Ticket, TicketState
from server.models.relational.delegations.objectives import Objective, ObjectiveState
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID, uuid4
from datetime import datetime, timezone
import json

#helper -> returns the cache key for the user's intervention list
def intervention_cache_key(user_id:UUID) -> str:
    return f'intervention:cache:{user_id}'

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
                             cache_db:CacheDatabase,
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
    payload = {
        'id':intervention_id,
        'conversation_thread_id':str(conversation_thread_id),
        'thread_id':thread_id,
        'message_to':message_to,
        'message_from':message_from,
        'summary':summary,
        'confirmation_question':confirmation_question,
        'created_at':datetime.now(timezone.utc).isoformat(),
        'replied_at':None
    }
    await cache_db.insert_list_item(
        cache_key=intervention_cache_key(user_id),
        value=json.dumps(payload),
        value_type=CacheValueType.INTERVENTION
    )
    await intervention_queues.get_queue(user_id).insert(payload)

    return intervention_id

#Worker -> retrieves the owned delegation and saves its outcome
async def complete_delegation(session_db:AsyncSession,
                              delegation:Ticket | Objective,
                              summary:str) -> str | None:
    if not summary.strip():
        raise ValueError('An outcome summary is required to complete the delegation.')

    model, state = (Ticket, TicketState) if isinstance(delegation, Ticket) else (Objective, ObjectiveState)
    result = await session_db.execute(select(model).where(
        model.id == delegation.id,
        model.user_id == delegation.user_id
    ).with_for_update())
    saved_delegation = result.scalar_one_or_none()
    if not saved_delegation:
        raise LookupError('Unable to find the delegation for this user.')
    if saved_delegation.status == state.COMPLETED.value:
        return None
    if saved_delegation.status != state.ACTIVE.value:
        raise ValueError('Only an active delegation can be completed.')

    goal = saved_delegation.objective
    saved_delegation.status = state.COMPLETED.value
    saved_delegation.completion_summary = summary.strip()
    try:
        await session_db.commit()
    except Exception:
        await session_db.rollback()
        raise

    return goal

#Worker -> queues the outcome and the saved exchange that supports it
async def queue_completion(intervention_queues:InterventionQueues,
                           cache_db:CacheDatabase,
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
    payload = {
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
    }
    await cache_db.insert_list_item(
        cache_key=intervention_cache_key(user_id),
        value=json.dumps(payload),
        value_type=CacheValueType.INTERVENTION
    )
    await intervention_queues.get_queue(user_id).insert(payload)
    return completion_id
