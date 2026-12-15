#File for the route for getting the user's objectives
from fastapi.routing import APIRouter
from fastapi.exceptions import HTTPException
from fastapi import Depends, Query
from server.dependency.dependencies import get_relational_database
from server.application.services.auths.utils import authenticate_user_session
from server.application.services.pages.utils import retrieve_objective_progress
from server.application.schemas.pages.objectives.models import (
    OngoingObjectives,
    UserObjectives,
    ObjectivesPageInfo
)
from server.models.relational.users.user import Users
from server.models.relational.delegations.objectives import Objective, ObjectiveState
from sqlalchemy import select, asc, desc
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Annotated
from datetime import datetime, timezone

"""global router for the objectives page"""
objective_page_router = APIRouter(prefix='/objectives', tags=['Router for the Objectives Page'])

"""Get route for the user's current objectives"""
@objective_page_router.get('/', response_model=ObjectivesPageInfo)
async def get_objectives(user:Annotated[Users, Depends(authenticate_user_session)],
                         session_db:Annotated[AsyncSession, Depends(get_relational_database)],
                         precursor:Annotated[str | None, Query()]=None,
                         cursor:Annotated[str | None, Query()]=None,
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

        #getting the page of active objectives in the requested direction
        if precursor:
            page_query = active_query.where(Objective.assigned_at > page_date).order_by(asc(Objective.assigned_at))
        elif cursor:
            page_query = active_query.where(Objective.assigned_at < page_date).order_by(desc(Objective.assigned_at))
        else:
            page_query = active_query.order_by(desc(Objective.assigned_at))

        current_objectives_query = await session_db.execute(page_query.limit(limit))
        current_objectives = current_objectives_query.scalars().all()

        #building the ongoing objectives for the current page
        ongoing_objectives = []
        for objective in current_objectives:
            current_progress = await retrieve_objective_progress(objective, session_db)

            #formatting the assigned date with the weekday last
            assigned_at = objective.assigned_at

            ongoing_objectives.append(OngoingObjectives(
                name=objective.name,
                objective=objective.objective,
                created_at=f'{assigned_at:%b} {assigned_at.day}, {assigned_at:%A}',
                current_progress=current_progress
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
