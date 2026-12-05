#File for the webhooks for the agent mail API 
from fastapi.routing import APIRouter
from fastapi.exceptions import HTTPException
from fastapi import Depends
from server.dependency.dependencies import (
    get_cache_db,
    get_relational_database
)
from server.application.services.webhooks.utils import (
    cache_key_events,
    cache_key_recieved,
    validate_agent_mail_events,
    validate_agent_mail_recived_webhook
)
from server.application.schemas.webhooks.models import (
    EmailMessage,
    DuplicateMessageResponse
)
from server.config.database import (
    CacheDatabase,
    CacheValueType
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Annotated
from agentmail import (
    MessageReceivedEvent,
    MessageDeliveredEvent,
    MessageRejectedEvent
)

"""Router for the AgentMail webhooks"""
agentmail_webhook_router = APIRouter(prefix='/webhook/AgentMail', 
                                     tags=['Router for the email channel webhooks.'])

"""Route for recieved webhook event -> AgentMail"""
@agentmail_webhook_router.post('/recieved', response_model=DuplicateMessageResponse)
async def agent_mail_recieved(
    message_response:Annotated[MessageDeliveredEvent | EmailMessage | None, Depends(validate_agent_mail_recived_webhook)],
    session_db:Annotated[AsyncSession, Depends(get_relational_database)],
    cache_db:Annotated[CacheDatabase, Depends(get_cache_db)]
):
    #check if event was already sent 
    if not message_response:
        return DuplicateMessageResponse(
            response='This email event has already been processed.'
        )

    
    pass

"""Route for the rejected/delivered webhook event"""
@agentmail_webhook_router.post('/events')
async def agentmail_webhook_events(
    message_response:Annotated[MessageDeliveredEvent | MessageRejectedEvent | None, Depends(validate_agent_mail_events)],
    session_db:Annotated[AsyncSession, Depends(get_relational_database)],
    cache_db:Annotated[CacheDatabase, Depends(get_cache_db)]
):
    pass
