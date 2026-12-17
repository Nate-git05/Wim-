#File for the routes that change the user's objectives
from datetime import datetime, timezone
from fastapi import Depends, HTTPException
from server.application.agent.reasoning_agent import AgentMessage, MessageType, ReasoningAgent
from server.application.routes.pages.objectives.get_objectives import objective_page_router
from server.application.schemas.pages.objectives.models import CreateObjectiveRequest, ObjectiveActionResponse
from server.application.services.auths.utils import authenticate_user_session
from server.application.services.calendar.google_calendar import calendar_tool_arguments
from server.application.services.pages.utils import update_objective_state
from server.dependency.dependencies import get_cache_db, get_relational_database, retrieve_reasoning_agent
from server.models.relational.agent.agent_address import AddressState, AgentAddress
from server.models.relational.channels.email.user_email import UserEmail
from server.config.database import CacheDatabase, CacheValueType
from server.models.relational.delegations.objectives import ObjectiveState
from server.models.relational.policies.email.responding_policy import EmailRespondingPolicy
from server.models.relational.users.user import Users
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Annotated
from uuid import uuid4
import json

"""Post route for creating an objective"""
@objective_page_router.post('/', status_code=202, response_model=ObjectiveActionResponse)
async def create_objective(objective_request:CreateObjectiveRequest,
                           user:Annotated[Users, Depends(authenticate_user_session)],
                           session_db:Annotated[AsyncSession, Depends(get_relational_database)],
                           cache_db:Annotated[CacheDatabase, Depends(get_cache_db)],
                           reasoning_agent:Annotated[ReasoningAgent, Depends(retrieve_reasoning_agent)]):
    try:
        #retrieving different queries
        agent_address_query = await session_db.execute(select(AgentAddress).where(and_(
            AgentAddress.user_id == user.id,
            AgentAddress.address_state == AddressState.ACTIVE,
            AgentAddress.agent_inbox_id == objective_request.communication_channel
        )))
        user_connected_email_query = await session_db.execute(select(UserEmail).where(and_(
            UserEmail.user_id == user.id,
            UserEmail.email_address == objective_request.communication_channel
        )))

        #getting the rows
        agent_address = agent_address_query.scalar_one_or_none()
        user_connected_email = user_connected_email_query.scalar_one_or_none()

        #checking which of the user's addresses was selected
        if not agent_address and not user_connected_email:
            raise HTTPException(status_code=404, detail='The sending address was not found.')

        if agent_address:
            sending_address = agent_address.agent_inbox_id
            policy_channel = EmailRespondingPolicy.agent_id_address == agent_address.id
            thread_agent_address = agent_address
        elif user_connected_email:
            sending_address = user_connected_email.email_address
            policy_channel = EmailRespondingPolicy.user_id_address == user_connected_email.id

            #the conversation thread also requires the user's agent address
            thread_agent_address_query = await session_db.execute(select(AgentAddress).where(and_(
                AgentAddress.user_id == user.id,
                AgentAddress.address_state == AddressState.ACTIVE
            )))
            thread_agent_address = thread_agent_address_query.scalar_one_or_none()
            if not thread_agent_address or not thread_agent_address.agent_inbox_id:
                raise HTTPException(status_code=409, detail='An active agent address is required for the conversation.')

        responding_policy = await session_db.scalar(select(EmailRespondingPolicy).where(
            EmailRespondingPolicy.user_id == user.id,
            policy_channel
        ))
        if not responding_policy:
            raise HTTPException(status_code=409, detail='The sending address needs a responding policy.')

        address_id = agent_address.id if agent_address else user_connected_email.id
        scheduling_tools = await calendar_tool_arguments(session_db, user.id) if agent_address else {}
        policy_instructions = responding_policy.instructions
        payload = {
            'id':str(uuid4()),
            'user_id':str(user.id),
            'agent_address_id':str(thread_agent_address.id),
            'address_id':str(address_id),
            'channel':'agentmail' if agent_address else 'email_engine',
            'sender':sending_address,
            'recipients':list(dict.fromkeys(objective_request.contacts_emails_to)),
            'name':objective_request.name,
            'objective':objective_request.objective,
            'instructions':objective_request.instructions,
            'required_confirmations':objective_request.required_confirmations,
            'assigned_at':datetime.now(timezone.utc).isoformat()
        }
    finally:
        await session_db.rollback()

    payload_key = f'agent:objective:{address_id}:{payload["id"]}'
    await cache_db.insert(payload_key, json.dumps(payload), CacheValueType.PENDING_EMAIL)

    objective_payload = {
        'id':payload['id'],
        'name':payload['name'],
        'objective':payload['objective'],
        'instructions':payload['instructions'],
        'required_confirmations':payload['required_confirmations'],
        'users':{'user':payload['sender'], 'contacted_users':payload['recipients']}
    }
    agent_message = AgentMessage(
        message_type=MessageType.OBJECTIVE,
        policy_instructions=policy_instructions,
        context_message=None,
        ticket_object=None,
        objective_payload=objective_payload
    )
    try:
        await reasoning_agent.run_agent(
            delegation=objective_payload['instructions'],
            agent_message=agent_message,
            objective_payload_key=payload_key,
            **({'tool_arguments':scheduling_tools} if scheduling_tools else {})
        )
    except Exception:
        return f'Objective {payload["id"]} was staged, but the Reasoning Agent did not finish.'

    return f'Objective {payload["id"]} was staged.'

"""Patch route for canceling an objective"""
@objective_page_router.patch('/{objective_id}/cancel', response_model=ObjectiveActionResponse)
async def cancel_objective(objective_id:str,
                           user:Annotated[Users, Depends(authenticate_user_session)],
                           session_db:Annotated[AsyncSession, Depends(get_relational_database)]):
    await update_objective_state(objective_id, user, session_db, ObjectiveState.CANCELED)
    return ObjectiveActionResponse(
        root='Objective was successfully canceled.'
    )

"""Patch route for handing an objective back to the user"""
@objective_page_router.patch('/{objective_id}/hand-back', response_model=ObjectiveActionResponse)
async def hand_back_objective(objective_id:str,
                              user:Annotated[Users, Depends(authenticate_user_session)],
                              session_db:Annotated[AsyncSession, Depends(get_relational_database)]):
    await update_objective_state(objective_id, user, session_db, ObjectiveState.HANDED_BACK)
    return ObjectiveActionResponse(
        root='Objective handed back to you.'
    )
