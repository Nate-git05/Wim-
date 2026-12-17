#File for the route for getting the user's objectives
from fastapi.routing import APIRouter
from fastapi.exceptions import HTTPException
from fastapi import Depends, Query
from server.dependency.dependencies import get_relational_database
from server.application.services.auths.utils import authenticate_user_session
from server.application.services.pages.utils import (
    retrieve_objective_progress,
    format_page_date
)
from server.application.schemas.pages.objectives.models import (
    OngoingObjectives,
    UserObjectives,
    ObjectivesPageInfo,
    ObjectivePageInfo,
    ObjectiveProgress
)
from server.models.document.conversations.conversation_progress import ConversationProgress
from server.models.graph.conversations.conversation import Conversations
from server.models.relational.agent.agent_address import AgentAddress
from server.models.relational.channels.email.user_email import UserEmail
from server.models.relational.conversations.conversation_thread import ConversationThread
from server.models.relational.users.user import Users
from server.models.relational.delegations.objectives import Objective, ObjectiveState
from sqlalchemy import select, asc, desc
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Annotated, Literal
from datetime import datetime, timezone
from uuid import UUID

"""global router for the objectives page"""
objective_page_router = APIRouter(prefix='/objectives', tags=['Router for the Objectives Page'])

"""Get route for the user's current objectives"""
@objective_page_router.get('/', response_model=ObjectivesPageInfo)
async def get_objectives(user:Annotated[Users, Depends(authenticate_user_session)],
                         session_db:Annotated[AsyncSession, Depends(get_relational_database)],
                         precursor:Annotated[str | None, Query()]=None,
                         cursor:Annotated[str | None, Query()]=None,
                         status:Literal['active', 'completed', 'all']='active',
                         limit:Annotated[int, Query(ge=1)]=4):
    if precursor and cursor:
        raise HTTPException(status_code=400, detail='Provide either precursor or cursor, not both.')

    #converting the pagination timestamp -> using UTC when no timezone was supplied
    page_date = None
    page_boundary = precursor or cursor
    if page_boundary:
        try:
            page_date = datetime.fromisoformat(page_boundary)
        except ValueError as error:
            raise HTTPException(status_code=400, detail='The pagination timestamp must be an ISO datetime.') from error
        if not page_date.tzinfo:
            page_date = page_date.replace(tzinfo=timezone.utc)

    try:
        #getting the user's active objectives
        active_query = select(Objective).where(
            Objective.user_id == user.id,
            Objective.status == ObjectiveState.ACTIVE.value
        )
        active_objectives_query = await session_db.execute(active_query)
        active_objectives = active_objectives_query.scalars().all()

        #getting the user's completed objectives
        completed_objectives_query = await session_db.execute(select(Objective).where(
            Objective.user_id == user.id,
            Objective.status == ObjectiveState.COMPLETED.value
        ))
        completed_objectives = completed_objectives_query.scalars().all()

        #getting the selected objective page in the requested direction
        list_query = active_query
        if status != 'active':
            list_query = select(Objective).where(Objective.user_id == user.id)
            if status == 'completed':
                list_query = list_query.where(Objective.status == ObjectiveState.COMPLETED.value)
        if precursor:
            page_query = list_query.where(Objective.assigned_at > page_date).order_by(asc(Objective.assigned_at))
        elif cursor:
            page_query = list_query.where(Objective.assigned_at < page_date).order_by(desc(Objective.assigned_at))
        else:
            page_query = list_query.order_by(desc(Objective.assigned_at))

        current_objectives_query = await session_db.execute(page_query.limit(limit))
        current_objectives = current_objectives_query.scalars().all()

        #building the ongoing objectives for the current page
        ongoing_objectives = []
        for objective in current_objectives:
            latest_progress = await retrieve_objective_progress(objective, session_db)

            ongoing_objectives.append(OngoingObjectives(
                id=str(objective.id),
                name=objective.name,
                objective=objective.objective,
                created_at=format_page_date(objective.assigned_at),
                current_progress=latest_progress.progress if latest_progress else None,
                last_progress_time=format_page_date(latest_progress.created_at) if latest_progress else '',
                status=getattr(objective, 'status', ObjectiveState.ACTIVE.value),
                contact=getattr(objective, 'contact_user', None)
            ))
    except Exception as error:
        raise HTTPException(status_code=500, detail='Unable to load your objectives right now.') from error

    #building the objective counts from the full lists
    user_objectives = UserObjectives(
        active=len(active_objectives),
        completed=len(completed_objectives)
    )

    #returning the page and the timestamps for its first and last objectives
    return ObjectivesPageInfo(
        ongoing_objectives=ongoing_objectives if ongoing_objectives else 'No ongoing objectives to show.',
        user_objectives=user_objectives,
        precursor=current_objectives[0].assigned_at.isoformat() if current_objectives else None,
        cursor=current_objectives[-1].assigned_at.isoformat() if current_objectives else None
    )

"""Get route for a specific objective"""
@objective_page_router.get('/{objective_id}', response_model=ObjectivePageInfo)
async def get_specific_objective(objective_id:str,
                                 user:Annotated[Users, Depends(authenticate_user_session)],
                                 session_db:Annotated[AsyncSession, Depends(get_relational_database)]):
    #casting the objective ID to match the SQL UUID column
    try:
        objective_uuid = UUID(objective_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail='The objective ID must be a valid UUID.') from error

    try:
        #getting the objective assigned to the authenticated user
        objective_query = await session_db.execute(select(Objective).where(
            Objective.id == objective_uuid,
            Objective.user_id == user.id
        ))
        objective = objective_query.scalar_one_or_none()
        if not objective:
            raise HTTPException(status_code=404, detail='Objective not found.')

        #getting the user's selected sending address
        if objective.user_address_id:
            address_query = select(UserEmail.email_address).where(
                UserEmail.id == objective.user_address_id,
                UserEmail.user_id == user.id
            )
        elif objective.agent_address_id:
            address_query = select(AgentAddress.agent_inbox_id).where(
                AgentAddress.id == objective.agent_address_id,
                AgentAddress.user_id == user.id
            )
        elif not objective.user_address_id and not objective.agent_address_id:
            raise HTTPException(status_code=409, detail='No sending address is assigned to this objective.')

        address_result = await session_db.execute(address_query)
        communication_channel = address_result.scalar_one_or_none()
        if not communication_channel:
            raise HTTPException(status_code=404, detail='The objective sending address was not found.')

        #getting the conversation thread assigned to the objective
        thread_query = await session_db.execute(select(ConversationThread).where(
            ConversationThread.objective_id == objective.id,
            ConversationThread.user_id == user.id
        ))
        conversation_thread = thread_query.scalar_one_or_none()

        if not conversation_thread:
            raise HTTPException(status_code=404, detail='No conversation thread was found for this objective.')

        #using the objective contact until the conversation exists in the graph
        conversation_channel = getattr(objective, 'contacts_emails_to', None) or [objective.contact_user]
        conversation = await Conversations.nodes.get_or_none(
            conversation_thread_id=str(conversation_thread.id)
        )
        if conversation:
            #getting the participants outside the sending mailbox
            participants = await conversation.email_participants.all()
            conversation_channel = []
            for participant in participants:
                email_address = participant.email_address
                if email_address and email_address.casefold() != communication_channel.casefold():
                    conversation_channel.append(email_address)

        #getting the progress history from the first update to the latest
        progress_documents = await ConversationProgress.find(
            ConversationProgress.conversation_thread_id == conversation_thread.id
        ).sort('created_at').to_list()
        progress = [
            ObjectiveProgress(name=update.name, progress=update.progress,
                              created_at=format_page_date(update.created_at) if getattr(update, 'created_at', None) else None)
            for update in progress_documents
        ]

        return ObjectivePageInfo(
            name=objective.name,
            objective=objective.objective,
            instructions=objective.instructions,
            communication_channel=communication_channel,
            conversation_channel=conversation_channel,
            progress=progress,
            status=getattr(objective, 'status', ObjectiveState.ACTIVE.value),
            assigned_at=format_page_date(objective.assigned_at) if getattr(objective, 'assigned_at', None) else None,
            required_confirmations=getattr(objective, 'confirmations_lst', None) or [],
            conversation_thread_id=conversation_thread.id
        )
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(status_code=500, detail='Unable to load your objective right now.') from error
