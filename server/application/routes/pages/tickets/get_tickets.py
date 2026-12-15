#File for the routes for getting the user's pending tickets
from datetime import datetime, timezone
from fastapi import Depends, HTTPException, Query
from fastapi.routing import APIRouter
from server.application.schemas.pages.tickets.models import (
    CachedTicket, TicketDetails, TicketEmail, TicketsPageInfo
)
from server.application.services.auths.utils import authenticate_user_session
from server.application.services.pages.utils import cached_email_contact, retrieve_ticket_contact
from server.application.services.webhooks.email_engine_utils import (
    email_cache_key, ticket_email_cache_key, ticket_info_cache_key
)
from server.config.database import CacheDatabase
from server.dependency.dependencies import get_cache_db
from server.models.graph.organizations.organization import Organization
from server.models.relational.users.user import Users
from typing import Annotated
from uuid import UUID
import json

"""Global router for the tickets page"""
tickets_page_router = APIRouter(prefix='/tickets', tags=['Router for the Tickets Page'])

"""Get route for the tickets page"""
@tickets_page_router.get('/', response_model=TicketsPageInfo)
async def get_tickets(user:Annotated[Users, Depends(authenticate_user_session)],
                      cache_db:Annotated[CacheDatabase, Depends(get_cache_db)],
                      precursor:Annotated[str | None, Query()]=None,
                      cursor:Annotated[str | None, Query()]=None,
                      limit:Annotated[int, Query(ge=1)]=4):
    if precursor and cursor:
        raise HTTPException(status_code=400, detail='Provide either precursor or cursor, not both.')

    #converting the supplied pagination cursor to a datetime
    page_date = None
    page_cursor = precursor or cursor
    if page_cursor:
        try:
            page_date = datetime.fromisoformat(page_cursor)
        except ValueError as error:
            raise HTTPException(status_code=400, detail='The pagination timestamp must be an ISO datetime.') from error
        if not page_date.tzinfo:
            page_date = page_date.replace(tzinfo=timezone.utc)

    #retrieving the pending tickets for the authenticated user
    pending_tickets = await cache_db.retrieve_list(email_cache_key(user.id))
    page_entries = []
    for raw_ticket in pending_tickets or []:
        try:
            ticket = json.loads(raw_ticket)
            if not isinstance(ticket, dict) or not isinstance(ticket.get('id'), str):
                continue
            created_at = datetime.fromisoformat(ticket['created_at'])
            ticket_id = UUID(ticket['id'])
        except (KeyError, TypeError, ValueError):
            continue

        if not created_at.tzinfo:
            created_at = created_at.replace(tzinfo=timezone.utc)
        if page_date and precursor and created_at <= page_date:
            continue
        if page_date and cursor and created_at >= page_date:
            continue
        page_entries.append((created_at, ticket_id, ticket))

    #ordering newer pages oldest first and older pages newest first
    page_entries.sort(key=lambda entry:entry[0], reverse=not precursor)
    cached_tickets:dict[UUID, CachedTicket] = {}
    page_dates = []
    for created_at, ticket_id, ticket in page_entries:
        info_key = ticket.get('info_key')
        if ticket_id in cached_tickets or not isinstance(info_key, str) or not info_key:
            continue
        raw_info = await cache_db.retrieve(info_key)
        try:
            info = json.loads(raw_info) if raw_info else None
            if not isinstance(info, dict):
                continue
            raw_email = await cache_db.retrieve(ticket_email_cache_key(ticket_id, user.id))
            email = json.loads(raw_email) if raw_email else None
            sender = email.get('from') if isinstance(email, dict) else None
            if isinstance(sender, dict):
                sender = sender.get('address')

            cached_tickets[ticket_id] = CachedTicket(
                id=info_key,
                name=info['name'],
                sender=sender or 'Unknown sender',
                description=info['summary']
            )
        except (KeyError, TypeError, ValueError):
            continue
        page_dates.append(created_at)
        if len(cached_tickets) == limit:
            break

    return TicketsPageInfo(
        num_cached_tickets=len(cached_tickets),
        cached_tickets=list(cached_tickets.values()) or 'No pending tickets found.',
        precursor=max(page_dates).isoformat() if page_dates else None,
        cursor=min(page_dates).isoformat() if page_dates else None
    )

"""Get route for a specific ticket's information"""
@tickets_page_router.get('/{ticket_id}', response_model=TicketDetails)
async def get_ticket_information(ticket_id:str,
                                 user:Annotated[Users, Depends(authenticate_user_session)],
                                 cache_db:Annotated[CacheDatabase, Depends(get_cache_db)]):
    #rebuilding the information key with the authenticated user's ID
    try:
        cached_id = UUID(ticket_id.split(':')[2])
    except (IndexError, ValueError) as error:
        raise HTTPException(status_code=404, detail='Pending ticket not found.') from error

    info_key = ticket_info_cache_key(cached_id, user.id)
    if ticket_id != info_key:
        raise HTTPException(status_code=404, detail='Pending ticket not found.')

    raw_info = await cache_db.retrieve(info_key)
    email_key = ticket_email_cache_key(cached_id, user.id)
    raw_email = await cache_db.retrieve(email_key)
    try:
        info = json.loads(raw_info) if raw_info else None
        email = json.loads(raw_email) if raw_email else None
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=404, detail='Pending ticket not found.') from error
    if not isinstance(info, dict) or not isinstance(email, dict):
        raise HTTPException(status_code=404, detail='Pending ticket not found.')

    sender = await retrieve_ticket_contact(email.get('from'))
    if not sender:
        raise HTTPException(status_code=404, detail='The pending ticket sender was not found.')

    organization_name = None
    if '@' in sender.address:
        domain = sender.address.rsplit('@', 1)[1].lower()
        organization = await Organization.nodes.get_or_none(domain=domain)
        if organization and organization.domain_name:
            organization_name = organization.domain_name

    recipients = []
    addresses = email.get('to')
    if isinstance(addresses, list):
        for address in addresses:
            contact = await retrieve_ticket_contact(address)
            if contact:
                recipients.append(contact)

    return TicketDetails(
        name=info['name'],
        organization=organization_name,
        sender=sender,
        recipients=recipients,
        summary=info['summary'],
        requested_actions=info.get('requested_actions', []),
        email_key=email_key
    )

"""Get route for the original ticket email"""
@tickets_page_router.get('/{ticket_id}/email', response_model=TicketEmail)
async def get_ticket_email(ticket_id:str,
                           user:Annotated[Users, Depends(authenticate_user_session)],
                           cache_db:Annotated[CacheDatabase, Depends(get_cache_db)]):
    #checking that the supplied email key belongs to the authenticated user
    try:
        cached_id = UUID(ticket_id.split(':')[2])
    except (IndexError, ValueError) as error:
        raise HTTPException(status_code=404, detail='Pending ticket email not found.') from error

    email_key = ticket_email_cache_key(cached_id, user.id)
    if ticket_id != email_key:
        raise HTTPException(status_code=404, detail='Pending ticket email not found.')

    raw_email = await cache_db.retrieve(email_key)
    try:
        email = json.loads(raw_email) if raw_email else None
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=404, detail='Pending ticket email not found.') from error
    if not isinstance(email, dict):
        raise HTTPException(status_code=404, detail='Pending ticket email not found.')

    sender = cached_email_contact(email.get('from'))
    if not sender:
        raise HTTPException(status_code=404, detail='The pending ticket sender was not found.')

    recipients = []
    addresses = email.get('to')
    if isinstance(addresses, list):
        for address in addresses:
            contact = cached_email_contact(address)
            if contact:
                recipients.append(contact)

    return TicketEmail(
        subject=email.get('subject'),
        text=email.get('text'),
        sent_at=email.get('sent_at'),
        sender=sender,
        recipients=recipients
    )
