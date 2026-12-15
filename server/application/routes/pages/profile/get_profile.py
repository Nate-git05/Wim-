from typing import Annotated
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from server.application.schemas.pages.profile.models import AgentInfo, ProfilePageInfo, UserInfo
from server.application.services.auths.utils import authenticate_user_session
from server.dependency.dependencies import get_relational_database
from server.models.relational.agent.agent_address import AddressState, AgentAddress
from server.models.relational.channels.email.user_email import UserEmail
from server.models.relational.users.user import Users


profile_page_router = APIRouter(prefix='/profile', tags=['Profile'])


@profile_page_router.get('/', response_model=ProfilePageInfo)
async def get_profile(
    user:Annotated[Users, Depends(authenticate_user_session)],
    session_db:Annotated[AsyncSession, Depends(get_relational_database)]
) -> ProfilePageInfo:
    # Load the agent mailbox owned by the signed-in user.
    agent_result = await session_db.execute(select(AgentAddress).where(AgentAddress.user_id == user.id))
    agent = agent_result.scalar_one()

    # Load the user's connected mailbox addresses in alphabetical order.
    email_result = await session_db.execute(
        select(UserEmail.email_address).where(UserEmail.user_id == user.id).order_by(UserEmail.email_address)
    )

    # Return null for both fields when the user has no connected mailboxes.
    emails = email_result.scalars().all()
    connected_emails = list(emails) if emails else None

    # Build the account details with a display name and formatted signup date.
    user_info = UserInfo(
        full_name=f'{user.first_name} {user.last_name}',
        username=user.username,
        member_since=user.created_at.strftime('%b %d, %Y')
    )
    # Translate the stored mailbox state into the label shown on the profile.
    agent_info = AgentInfo(
        agent_address=agent.agent_inbox_id,
        state='Active and reachable' if agent.address_state == AddressState.ACTIVE else 'Inactive'
    )
    return ProfilePageInfo(
        user_info=user_info,
        agent_info=agent_info,
        connected_emails=connected_emails,
        num_connected_emails=len(emails) if emails else None
    )
