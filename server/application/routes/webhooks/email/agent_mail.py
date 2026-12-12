#File for the webhooks for the agent mail API 
from fastapi.routing import APIRouter
from fastapi.exceptions import HTTPException
from fastapi import Depends
from server.dependency.dependencies import (
    get_cache_db,
    get_relational_database,
    get_triage_agent,
    retrieve_reasoning_agent,
    get_agentmail_client, 
    get_agent_skills
)
from server.application.services.webhooks.utils import (
    cache_key_events,
    cache_key_recieved,
    validate_agent_mail_events,
    validate_agent_mail_recived_webhook,
    check_if_address_in_graph,
    check_if_org_in_graph
)
from server.application.schemas.webhooks.models import (
    EmailMessage,
    DuplicateMessageResponse
)
from server.config.database import (
    CacheDatabase,
    CacheValueType
)
from server.models.relational.conversations.conversation_thread import ConversationThread
from server.models.relational.agent.agent_address import (
    AgentAddress,
    AddressState
)
from server.models.relational.policies.email.accepting_policy import EmailAcceptingPolicy
from server.models.relational.policies.email.responding_policy import EmailRespondingPolicy
from server.models.graph.organizations.organization import Organization
from server.models.graph.channels.emails.email_channel import EmailChannel
from server.application.agent.triage_agent import (
    ContextInput,
    TriageAgent,
    AgentType
)
from server.application.agent.reasoning_agent import (
    AgentMessage, 
    ReasoningAgent
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from typing import Annotated
from agentmail import (
    AgentMail,
    MessageReceivedEvent,
    MessageDeliveredEvent,
    MessageRejectedEvent
)
import json
from uuid import UUID

"""Router for the AgentMail webhooks"""
agentmail_webhook_router = APIRouter(prefix='/webhook/AgentMail', 
                                     tags=['Router for the email channel webhooks.'])

"""Route for recieved webhook event -> AgentMail"""
@agentmail_webhook_router.post('/recieved', response_model=DuplicateMessageResponse)
async def agent_mail_recieved(
    message_response:Annotated[MessageReceivedEvent| EmailMessage | None, Depends(validate_agent_mail_recived_webhook)],
    session_db:Annotated[AsyncSession, Depends(get_relational_database)],
    cache_db:Annotated[CacheDatabase, Depends(get_cache_db)],
    agent_mail_client:Annotated[AgentMail, Depends(get_agentmail_client)],
    triage_agent:Annotated[TriageAgent, Depends(get_triage_agent)],
    reasoning_agent:Annotated[ReasoningAgent, Depends(retrieve_reasoning_agent)],
    skills_dict:Annotated[dict, Depends(get_agent_skills)],
    LENGTH:int=1
):
    #check if event was already sent 
    if not message_response:
        return DuplicateMessageResponse(
            response='This email event has already been processed.'
        )

    #getting agent inbox
    try:
        #inbox id to retrieve agents inbox
        if isinstance(message_response, EmailMessage):
            inbox_id = message_response.inbox_id
        else:
            inbox_id = message_response.message.to

        #getting agent's inbox
        agent_inbox = agent_mail_client.inboxes.get(
            inbox_id=inbox_id
        )
    except Exception:
        raise HTTPException(
            status_code=400,
            detail=''
        )

    #getting the users instructions 
    try:
        user_id_str = agent_inbox.metadata.get('user_id')
        user_id = UUID(user_id_str)

        #querying the agent address
        agent_address_query = await session_db.execute(select(AgentAddress).where(and_(
            AgentAddress.agent_inbox_id == agent_inbox.inbox_id,
            AgentAddress.user_id == user_id,
            AgentAddress.address_state == AddressState.ACTIVE.value
        )))
        agent_address = agent_address_query.scalar_one_or_none()

        #check if address was queried 
        if agent_address:
            accepting_policy_query = await session_db.execute(select(EmailAcceptingPolicy).where(and_(
                EmailAcceptingPolicy.agent_address_id == agent_address.id,
                EmailAcceptingPolicy.policy_address == agent_address.agent_inbox_id
            )))
            accepting_policy = accepting_policy_query.scalar_one_or_none()

            #check if policy was found 
            if not accepting_policy:
                raise Exception('')
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=''
        )
    except Exception:
        raise HTTPException(
            status_code=500, 
            detail=''
        )

    #building up the message for the context agent 
    if isinstance(message_response, MessageReceivedEvent):
        #getting the message thread
        threads = agent_mail_client.threads.get(
            thread_id=message_response.thread.thread_id
        )

        #looping through thread messages
        thread_lst = [] 
        for message in threads.messages:
            message_thread = {
                'thread_id':message.thread_id,
                'from_':message.from_,
                'to':message.to,
                'cc':message.cc,
                'subject':message.subject,
                'message':message.extracted_text,
            }

            thread_lst.append(message_thread) #appending the thread -> list 

        #current email just sent 
        current_email = {
            'thread_id':message_response.message.thread_id,
            'from_':message_response.message.from_,
            'to':message_response.message.to,
            'subject':message_response.message.subject,
            'message':message_response.message.extracted_text
        }
        current_email_str = json.dumps(current_email) 

        #checking length of the lst 
        if len(thread_lst) <= LENGTH:
            context_message = ContextInput(
                policy_instructions=accepting_policy.instructions,
                previous_thread=None,
                current_email=current_email_str,
                agent_channel=True
            )
        else:
            context_message = ContextInput(
                policy_instructions=accepting_policy.instructions,
                previous_thread=json.dumps(thread_lst),
                current_email=current_email_str,
                agent_channel=True
            )

    #if email message was passed 
    else:
        pass
    #running the context and reasoning agents
    try:
        agent_context = await triage_agent.create_run_context_agent(
            message=context_message,
            agent_type=AgentType.CONTEXT,
            skills_dict=skills_dict
        )
        if not agent_context.conversation_context:
            raise Exception('')

        #runs helpers checks if the message message sent from user already exists 
        await check_if_address_in_graph()

        #checks if org is in graph 
        if agent_context.conversation_context.organization:
            await check_if_org_in_graph()

    except Exception:
        raise HTTPException(
            status_code=500,
            detail=''
        )


"""Route for the rejected/delivered webhook event"""
@agentmail_webhook_router.post('/events')
async def agentmail_webhook_events(
    message_response:Annotated[MessageReceivedEvent | MessageRejectedEvent | None, Depends(validate_agent_mail_events)],
    session_db:Annotated[AsyncSession, Depends(get_relational_database)],
    cache_db:Annotated[CacheDatabase, Depends(get_cache_db)]
):
    pass
