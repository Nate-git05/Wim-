#File for the route for the home page 
from fastapi.routing import APIRouter
from fastapi.exceptions import HTTPException
from fastapi import Depends
from server.dependency.dependencies import (
    get_relational_database,
    get_cache_db
)
from server.application.services.auths.utils import authenticate_user_session
from server.config.database import CacheDatabase
from server.models.relational.users.user import Users
from server.models.relational.agent.agent_address import (
    AgentAddress,
    AddressState
)
from server.models.relational.channels.email.user_email import UserEmail
from server.models.relational.delegations.tickets import (
    Ticket,
    TicketState
)
from server.models.relational.delegations.objectives import (
    Objective, 
    ObjectiveState
)
from server.models.relational.inbox.inbox_message import InboxMessage
from server.application.schemas.pages.home.models import (
    LatestActivity,
    LatestDelegation,
    HomePageInfo,
)
from server.application.schemas.pages.home.enums import (
    InboxMessageState
)
from server.application.services.webhooks.email_engine_utils import email_cache_key
from server.application.agent.tools.definitions.email.intervene_user import intervention_cache_key, is_agentmail_intervention
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc
from typing import Annotated
from datetime import datetime, timezone
import json

"""global router for the home page"""
home_page_router = APIRouter(prefix='/home', tags=['Router for the Home Page'])

"""Get route for the Home Page"""
@home_page_router.get('/', response_model=HomePageInfo)
async def get_home_page(user:Annotated[Users, Depends(authenticate_user_session)],
                        session_db:Annotated[AsyncSession, Depends(get_relational_database)],
                        cache_db:Annotated[CacheDatabase, Depends(get_cache_db)],
                        LIMIT:int=3):
    #database query for the user's agent address 
    try:
        agent_address_query = await session_db.execute(select(AgentAddress).where(
            AgentAddress.user_id == user.id
        ))
        agent_address = agent_address_query.scalar_one_or_none()

        #check if address was queried 
        if not agent_address:
            raise HTTPException(status_code=500, detail='Unable to find your Wim agent address.')

        #querying the users connected accounts 
        user_connected_accounts_query = await session_db.execute(select(UserEmail).where(
            UserEmail.user_id == user.id
        ))
        user_connected_accounts = user_connected_accounts_query.scalars().all() 

        #getting the current pending tickets 
        cache_key = email_cache_key(
            user_id=user.id
        )
        pending_tickets = await cache_db.retrieve_list(cache_key)

        #getting the current active jobs 
        current_tickets_query = await session_db.execute(select(Ticket).where(and_(
            Ticket.user_id == user.id, 
            Ticket.status == TicketState.ACTIVE.value
        )))
        current_tickets = current_tickets_query.scalars().all()

        #getting the current objectives 
        current_objectives_query = await session_db.execute(select(Objective).where(and_(
            Objective.user_id == user.id,
            Objective.status == ObjectiveState.ACTIVE.value
        )))
        current_objectives = current_objectives_query.scalars().all()

        #getting the latest delegation 
        latest_intervene = None
        cache_key = intervention_cache_key(
            user_id=user.id
        )
        cached_lst = await cache_db.retrieve_list(cache_key)

        #getting the intervene list
        intervenes_lst = []
        for item in cached_lst:
            item_loaded = json.loads(item)

            #check if item is dict 
            if not isinstance(item_loaded, dict):
                raise ValueError('The cached intervention must be a JSON object.')

            if item_loaded.get('type') == 'completion' or is_agentmail_intervention(item_loaded):
                continue #iteration continues -> if not question
            else:
                intervenes_lst.append(item_loaded)

        #check if intervene lst None 
        if not intervenes_lst:
            latest_intervene = 'Nothing needs your attention right now.'
        else:
            item:dict = intervenes_lst[-1] #latest item
            sent_at_date_str = item.get('created_at')
            if (not isinstance(sent_at_date_str, str)) or (not sent_at_date_str):
                raise ValueError('The latest cached intervention is missing its creation date.')

            #formatting date object 
            sent_at_date = datetime.fromisoformat(sent_at_date_str)
            sent_at = sent_at_date.strftime("%A, %B %d")

            #latest intervention
            latest_intervene = LatestDelegation(
                summary=item.get('summary'),
                question=item.get('confirmation_question'),
                sent_at=sent_at
            )

        user_activity_query = await session_db.execute(select(InboxMessage).where(and_(
            InboxMessage.user_id == user.id,
            InboxMessage.status == InboxMessageState.UNREAD.value
        )).order_by(desc(InboxMessage.created_at)).limit(limit=LIMIT))
        user_activity = user_activity_query.scalars().all()

        #check if activities 
        latest_activities = []
        for activity in user_activity:
            returned_activity = LatestActivity(
                activity_name=activity.name,
                activity_description=activity.description, 
                activity_type=activity.message_type, 
                created_at=activity.created_at.strftime("%b %d, %-I:%M %p")
            )

            latest_activities.append(returned_activity)
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(status_code=500, detail='Unable to load your home page right now.') from error

    #returns pydantic model -> HomePageInfo
    return HomePageInfo(
        current_date=datetime.now(timezone.utc).isoformat(),
        user_first_name=user.first_name, 
        agent_mail_id=agent_address.agent_inbox_id, 
        agent_mail_state='Active' if agent_address.address_state == AddressState.ACTIVE.value else 'Deactivated',
        num_of_connected_accounts=len(user_connected_accounts),
        num_of_pending_tickets=len(pending_tickets),
        num_of_active_jobs=len(current_objectives) + len(current_tickets),
        latest_delegation=latest_intervene,
        latest_activitess=latest_activities if latest_activities else None
    )
