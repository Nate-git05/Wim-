#File for the helpers used by the page routes
from fastapi import HTTPException
from server.application.schemas.pages.tickets.models import TicketContact
from server.models.graph.channels.emails.email_channel import EmailChannel
from server.application.services.webhooks.agentmail_utils import (
    check_if_address_in_graph,
    check_if_org_in_graph
)
from server.models.document.conversations.conversation_progress import ConversationProgress
from server.models.relational.conversations.conversation_thread import ConversationThread
from server.models.relational.delegations.objectives import Objective, ObjectiveState
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime
from uuid import UUID
from server.models.relational.users.user import Users

#helper -> reads an address and display name from the original email payload
def cached_email_contact(value:dict | str | None) -> TicketContact | None:
    address = value.get('address') if isinstance(value, dict) else value
    if not isinstance(address, str) or not address.strip():
        return None

    name = value.get('name') if isinstance(value, dict) else None
    return TicketContact(
        address=address.strip(),
        name=name.strip() if isinstance(name, str) and name.strip() else None
    )

#helper -> adds the graph name when the email address has a validated owner
async def retrieve_ticket_contact(value:dict | str | None) -> TicketContact | None:
    address = value.get('address') if isinstance(value, dict) else value
    if not isinstance(address, str) or not address.strip():
        return None

    address = address.strip()
    channel = await EmailChannel.nodes.get_or_none(email_address=address)
    if channel and channel.validated:
        for owner in await channel.user_channel.all():
            if owner.name:
                return TicketContact(address=address, name=owner.name)
    return TicketContact(address=address)

#Domains for personal email providers
CONSUMER_EMAIL_DOMAINS = {
    'gmail.com', 'googlemail.com', 'outlook.com', 'hotmail.com', 'live.com', 'msn.com',
    'yahoo.com', 'ymail.com', 'icloud.com', 'me.com', 'mac.com', 'aol.com',
    'proton.me', 'protonmail.com'
}

#helper -> adds the objective's recipients and their organizations to the graph
async def check_objective_recipients_in_graph(recipients:list[str],
                                             user_address:str):
    checked_addresses = {user_address.casefold()}
    for recipient in recipients:
        normalized_address = recipient.casefold()
        if normalized_address in checked_addresses:
            continue

        address_node = await check_if_address_in_graph(
            contact_address=recipient,
            user_address=user_address
        )
        domain = normalized_address.rsplit('@', 1)[1]
        if domain not in CONSUMER_EMAIL_DOMAINS:
            await check_if_org_in_graph(
                organization_address=recipient,
                address_node=address_node,
                user_address=user_address
            )
        checked_addresses.add(normalized_address)

#helper -> formats the date shown on a page
def format_page_date(value:datetime) -> str:
    return f'{value:%b} {value.day}, {value:%A}'

"""Helper -> retrieves the latest progress for an objective"""
async def retrieve_objective_progress(objective:Objective,
                                      session_db:AsyncSession) -> ConversationProgress | None:
    #getting the conversation thread assigned to the objective
    thread_query = await session_db.execute(select(ConversationThread).where(
        ConversationThread.objective_id == objective.id,
        ConversationThread.user_id == objective.user_id
    ))
    conversation_thread = thread_query.scalar_one_or_none()
    if not conversation_thread:
        return None

    #getting the most recent progress update for the thread
    return await ConversationProgress.retrieve_latest(conversation_thread.id)

#Updating an active objective owned by the authenticated user
async def update_objective_state(objective_id:str,
                                 user:Users,
                                 session_db:AsyncSession,
                                 status:ObjectiveState):
    try:
        objective_uuid = UUID(objective_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail='The objective ID must be a valid UUID.') from error

    audit_field = Objective.canceled_at if status == ObjectiveState.CANCELED else Objective.handed_back_at
    statement = update(Objective).where(
        Objective.id == objective_uuid,
        Objective.user_id == user.id,
        Objective.status == ObjectiveState.ACTIVE.value
    ).values({
        Objective.status:status.value,
        audit_field:func.now()
    }).returning(Objective.id)

    try:
        result = await session_db.execute(statement)
        if not result.scalar_one_or_none():
            raise HTTPException(status_code=404, detail='Active objective not found.')
        await session_db.commit()
    except Exception:
        await session_db.rollback()
        raise
