#File for the route for username/identity creation
from fastapi.exceptions import HTTPException
from fastapi import Depends
from server.application.routes.auth.onboard.signup import auth_router
from server.dependency.dependencies import (
    get_relational_database,
    get_agent_skills,
    get_agentmail_client,
    get_default_domain,
    get_triage_agent
)
from server.application.agent.triage_agent import AgentType, PolicyAgentMessage, PolicyProposal, TriageAgent
from server.application.schemas.pages.profile.models import MailboxPolicyPrompts
from server.models.relational.policies.email.accepting_policy import EmailAcceptingPolicy
from server.models.relational.policies.email.responding_policy import EmailRespondingPolicy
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
from logging import getLogger
from agentmail import AgentMail
from agentmail.core.api_error import ApiError
from agentmail.inboxes import CreateInboxRequest

logger = getLogger(__name__)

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
    try:
        agent_inbox = agent_mail_api.inboxes.get(
            inbox_id=f'{user_info.username}@{DEFAULT_DOMAIN}'
        )
    except ApiError as error:
        if error.status_code != 404:
            await session_db.rollback()
            raise HTTPException(status_code=502, detail='Unable to look up your agent inbox.') from error
        try:
            agent_inbox = agent_mail_api.inboxes.create(request=inbox_request)
        except ApiError as creation_error:
            await session_db.rollback()
            body = creation_error.body if isinstance(creation_error.body, dict) else {}
            if body.get('code') == 'resource_taken':
                raise HTTPException(
                    status_code=409,
                    detail='That AgentMail address is already taken. Choose a different username.'
                ) from creation_error
            raise HTTPException(status_code=502, detail='Unable to create your agent inbox.') from creation_error
    else:
        if (agent_inbox.metadata or {}).get('user_id') != str(user.id):
            await session_db.rollback()
            raise HTTPException(status_code=409, detail='That agent inbox is already taken.')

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
        await agent_address_channel.save()
        await user_channel.email.connect(agent_address_channel)

        await session_db.commit() #commiting SQL transaction
    except Exception as error:
        logger.error('Account setup failed while saving the agent address (%s).', type(error).__name__)
        await session_db.rollback()
        raise HTTPException(
            status_code=500,
            detail='Unable to complete your account setup. Please try again.'
        )

    #response to client 
    return SetupResponse(
        response=f'{user.first_name}, your username has been created successfully.'
    )


"""Route for the user to configure the policies for their agent address"""
@auth_router.put('/setup/policies', response_model=PolicyProposal)
async def configure_agent_policies(
    prompts:MailboxPolicyPrompts,
    user:Annotated[Users, Depends(authenticate_user_session)],
    session_db:Annotated[AsyncSession, Depends(get_relational_database)],
    triage_agent:Annotated[TriageAgent, Depends(get_triage_agent)],
    skills:Annotated[dict, Depends(get_agent_skills)]
) -> PolicyProposal:
    #retrieving the agent address owned by the authenticated user
    user_id = user.id
    address_query = select(AgentAddress).where(
        AgentAddress.user_id == user_id,
        AgentAddress.address_state == AddressState.ACTIVE,
        AgentAddress.agent_inbox_id.is_not(None)
    )
    try:
        if not await session_db.scalar(address_query):
            raise HTTPException(status_code=409, detail='Set up your agent address before configuring policies.')
    finally:
        await session_db.rollback()

    #generating the accepting and responding policies from the user's prompts
    try:
        proposal = await triage_agent.create_run_policy_agent(
            policy_message=PolicyAgentMessage(
                accepting_preferences=prompts.accepting_prompt,
                responding_preference=prompts.responding_prompt
            ),
            agent_type=AgentType.POLICY,
            skills_dict=skills
        )
    except Exception as error:
        logger.error('Agent policy generation failed (%s).', type(error).__name__)
        raise HTTPException(status_code=502, detail='Unable to generate your agent policies. Please try again.') from error

    #locking the agent address while saving both policies in one transaction
    try:
        agent_address = await session_db.scalar(address_query.with_for_update())
        if not agent_address:
            raise HTTPException(status_code=409, detail='Set up your agent address before configuring policies.')

        accepting = await session_db.scalar(select(EmailAcceptingPolicy).where(
            EmailAcceptingPolicy.agent_address_id == agent_address.id,
            EmailAcceptingPolicy.user_id == user_id
        ))
        responding = await session_db.scalar(select(EmailRespondingPolicy).where(
            EmailRespondingPolicy.agent_id_address == agent_address.id,
            EmailRespondingPolicy.user_id == user_id
        ))
        now = datetime.now(timezone.utc)
        if not accepting:
            accepting = EmailAcceptingPolicy(
                user_id=user_id, agent_address_id=agent_address.id,
                policy_address=agent_address.agent_inbox_id, created_at=now
            )
            session_db.add(accepting)
        if not responding:
            responding = EmailRespondingPolicy(
                user_id=user_id, agent_id_address=agent_address.id, created_at=now
            )
            session_db.add(responding)

        for policy, generated in ((accepting, proposal.accepting_policy), (responding, proposal.responding_policy)):
            policy.name = generated.name
            policy.description = generated.description
            policy.instructions = generated.instructions
            policy.updated_at = now
        await session_db.commit()
    except HTTPException:
        await session_db.rollback()
        raise
    except Exception as error:
        await session_db.rollback()
        logger.error('Saving agent policies failed (%s).', type(error).__name__)
        raise HTTPException(status_code=500, detail='Unable to save your agent policies. Please try again.') from error

    return proposal
