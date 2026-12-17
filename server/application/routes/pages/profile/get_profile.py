from typing import Annotated
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from server.application.schemas.pages.profile.models import AgentInfo, ChannelPolicy, ProfileChannel, ProfilePageInfo, UserInfo
from server.application.services.auths.utils import authenticate_user_session
from server.dependency.dependencies import get_relational_database
from server.models.relational.agent.agent_address import AddressState, AgentAddress
from server.models.relational.channels.email.user_email import UserEmail
from server.models.relational.users.user import Users
from server.models.relational.policies.email.accepting_policy import EmailAcceptingPolicy
from server.models.relational.policies.email.responding_policy import EmailRespondingPolicy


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
        member_since=user.created_at.strftime('%b %d, %Y'),
        email=getattr(user, 'email', None)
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


@profile_page_router.get('/channels', response_model=list[ProfileChannel])
async def get_profile_channels(
    user:Annotated[Users, Depends(authenticate_user_session)],
    session:Annotated[AsyncSession, Depends(get_relational_database)]
) -> list[ProfileChannel]:
    agents = await session.scalars(select(AgentAddress).where(AgentAddress.user_id == user.id))
    channels = [
        ProfileChannel(id=agent.id, address=agent.agent_inbox_id, provider='agentmail')
        for agent in agents if agent.agent_inbox_id
    ]
    accounts = await session.scalars(select(UserEmail).where(
        UserEmail.user_id == user.id
    ).order_by(UserEmail.email_address))
    channels.extend(ProfileChannel(id=account.id, address=account.email_address, provider='email_engine') for account in accounts)
    accepting = await session.scalars(select(EmailAcceptingPolicy).where(EmailAcceptingPolicy.user_id == user.id))
    responding = await session.scalars(select(EmailRespondingPolicy).where(EmailRespondingPolicy.user_id == user.id))
    accepting_by_id = {policy.agent_address_id or policy.user_address_id:policy for policy in accepting}
    responding_by_id = {policy.agent_id_address or policy.user_id_address:policy for policy in responding}
    for channel in channels:
        for attribute, policies in (('accepting_policy', accepting_by_id), ('responding_policy', responding_by_id)):
            if policy := policies.get(channel.id):
                setattr(channel, attribute, ChannelPolicy(name=policy.name, description=policy.description))
    return channels
