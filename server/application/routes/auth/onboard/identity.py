#File for the route for username/identity creation
from fastapi.exceptions import HTTPException
from fastapi import Depends
from server.application.routes.auth.onboard.signup import auth_router
from server.dependency.dependencies import (
    get_relational_database,
    get_agentmail_client,
    get_default_domain
)
from server.models.relational.users.user import Users
from server.models.relational.agent.agent_address import (
    AgentAddress,
    AddressState
)
from server.models.graph.channels.emails.email_channel import EmailChannel
from server.models.graph.users.user_channel import Channels
from server.application.services.auths.utils import (
    authenticate_user_session
)
from server.application.schemas.auth.onboard.signup import (
    UsernameSetup,
    SetupResponse
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Annotated
from datetime import datetime, timezone
from agentmail import AgentMail
from agentmail.inboxes import CreateInboxRequest

"""Route for the user to configure username/agent address"""
@auth_router.post('/setup', response_model=SetupResponse)
async def configure_username_address(user_info:UsernameSetup,
                                     user:Annotated[Users, Depends(authenticate_user_session)],
                                     session_db:Annotated[AsyncSession, Depends(get_relational_database)],
                                     agent_mail_api:Annotated[AgentMail, Depends(get_agentmail_client)],
                                     DEFAULT_DOMAIN:Annotated[str, Depends(get_default_domain)]):
    #database query -> check if username exists 
    try:
        username_exists_query = await session_db.execute(select(Users).where(
            Users.username == user_info.username
        ))
        username_exists = username_exists_query.scalar_one_or_none()
    except Exception:
        raise HTTPException(
            status_code=500,
            detail='Unable to check username availability. Please try again.'
        )

    #ccheck if username exists 
    if username_exists:
        raise HTTPException(
            status_code=400,
            detail='That username is already taken. Please choose another.'
        )

    #building agent address object 
    new_agent_address = AgentAddress(
        display_name=f'{user.first_name} {user.last_name} - Wim Agent',
        domain=DEFAULT_DOMAIN,
        address_state=AddressState.ACTIVE,
        user_id=user.id,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc)
    )

    #Staging/flushing agent address object 
    try:
        session_db.add(new_agent_address)
        await session_db.flush()
    except Exception:
        await session_db.rollback()
        raise HTTPException(
            status_code=400,
            detail='Unable to save your agent address. Please try again.'
        )
    
    #configuring the agents inbox -> AgentMail
    inbox_request = CreateInboxRequest(
        username=user_info.username,
        domain=DEFAULT_DOMAIN,
        display_name=new_agent_address.display_name,
        client_id=str(new_agent_address.id),
        metadata={
            'user_id':str(user.id),
        }
    )
    agent_inbox = agent_mail_api.inboxes.create(
        request=inbox_request
    )

    #background task -> user recieves email from agent address

    #staging/commiting new agent address
    try:
        #updating user attributes 
        user.username = user_info.username
        user.updated_at = datetime.now(timezone.utc)

        new_agent_address.agent_inbox_id = agent_inbox.inbox_id #email address for agent 

        #defining agent address in neo4j
        agent_address_channel = EmailChannel(
            address_id=new_agent_address.id,
            email_address=new_agent_address.agent_inbox_id,
            validated=True,
            created_at=datetime.now(timezone.utc),
            validated_at=datetime.now(timezone.utc)
        )

        #adding the address to the users channel
        user_channel = await Channels.nodes.get(
            user_id=new_agent_address.user_id
        )
        if not user_channel:
            raise Exception('Unable to find the user channel for the agent email address.')

        #mapping relationship user channel -> agent address
        await user_channel.email.connect(agent_address_channel)
        await agent_address_channel.save() #saves node neo4j

        await session_db.commit() #commiting SQL transaction
    except Exception:
        await session_db.rollback()
        raise HTTPException(
            status_code=500,
            detail='Unable to complete your account setup. Please try again.'
        )

    #response to client 
    return SetupResponse(
        response=f'{user.first_name}, your username has been created successfully.'
    )
