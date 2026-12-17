"""Authenticated views of Wim's communication network."""
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from neomodel import adb
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from server.application.schemas.pages.network.models import (
    NetworkDetail, NetworkEntry, NetworkPage, NetworkThread, ThreadExchange
)
from server.application.services.auths.utils import authenticate_user_session
from server.dependency.dependencies import get_relational_database
from server.models.document.conversations.conversation_thread import ThreadMessage
from server.models.relational.conversations.conversation_thread import ConversationThread
from server.models.relational.users.user import Users

network_page_router = APIRouter(prefix='/network', tags=['Network'])
NetworkKind = Literal['conversations', 'organizations', 'people']
CurrentUser = Annotated[Users, Depends(authenticate_user_session)]
Database = Annotated[AsyncSession, Depends(get_relational_database)]

# SQL ownership authorizes conversation history even when graph nodes are shared.
CONVERSATIONS = """
    MATCH (conversation:Conversations)
    WHERE conversation.conversation_thread_id IN $threads
    OPTIONAL MATCH (participant:EmailChannel)-[:PARTICIPATES_IN]->(conversation)
    WITH conversation, collect(DISTINCT participant.email_address) AS participants
    RETURN {id: conversation.conversation_thread_id,
            name: coalesce(conversation.conversation_name, 'Conversation'),
            description: conversation.conversation_description,
            participant_count: size(participants), thread_count: 1,
            participants: participants} AS entry
    ORDER BY conversation.started_at DESC, entry.id
"""

CONTACTS = """
    MATCH (owner:Channels {user_id: $user})-[:OWNS]->(channel:EmailChannel)
    CALL (channel) {
        MATCH (channel)-[:COMMUNICATES]-(contact:EmailChannel)
        RETURN contact
        UNION
        MATCH (channel)-[:PARTICIPATES_IN]->(conv:Conversations)<-[:PARTICIPATES_IN]-(contact:EmailChannel)
        WHERE conv.conversation_thread_id IN $threads
        RETURN contact
    }
    WITH DISTINCT owner, contact
    WHERE NOT (owner)-[:OWNS]->(contact) AND contact.email_address IS NOT NULL
    OPTIONAL MATCH (organization:Organization)-[:APART_OF]->(contact)
    RETURN DISTINCT {id: contact.email_address, name: contact.email_address,
                     address: contact.email_address, domain: organization.domain,
                     organization: organization.domain_name} AS entry
    ORDER BY entry.name
"""

ORGANIZATIONS = """
    MATCH (:Channels {user_id: $user})-[:OWNS]->(:EmailChannel)<-[:COMMUNICATES]-(organization:Organization)
    RETURN DISTINCT {id: organization.domain,
                     name: coalesce(organization.domain_name, organization.domain),
                     domain: organization.domain} AS entry
    ORDER BY entry.name
"""


async def owned_thread_ids(session:AsyncSession, user_id:UUID) -> list[str]:
    rows = await session.scalars(select(ConversationThread.id).where(ConversationThread.user_id == user_id))
    return [str(thread_id) for thread_id in rows]


async def network_entries(user_id:UUID, threads:list[str]) -> dict:
    parameters = {'user':str(user_id), 'threads':threads}
    conversations, _ = await adb.cypher_query(CONVERSATIONS, parameters)
    contacts, _ = await adb.cypher_query(CONTACTS, parameters)
    organizations, _ = await adb.cypher_query(ORGANIZATIONS, parameters)
    people = {}
    orgs = {row[0]['id']:row[0] for row in organizations if row[0]['id']}
    for contact, in contacts:
        people[contact['id']] = contact
        domain = contact['domain']
        if domain and domain not in orgs:
            orgs[domain] = {'id':domain, 'domain':domain, 'name':contact['organization'] or domain}
    for organization in orgs.values():
        organization['contact_count'] = sum(contact['domain'] == organization['domain'] for contact in people.values())
    return {'conversations':[row[0] for row in conversations], 'people':list(people.values()),
            'organizations':sorted(orgs.values(), key=lambda entry:entry['name'].casefold())}


@network_page_router.get('/', response_model=NetworkPage)
async def get_network(
    user:CurrentUser, session:Database, tab:NetworkKind='conversations',
    q:Annotated[str, Query(max_length=200)]='',
    offset:Annotated[int, Query(ge=0)]=0, limit:Annotated[int, Query(ge=1, le=50)]=12
) -> NetworkPage:
    entries = await network_entries(user.id, await owned_thread_ids(session, user.id))
    term = q.strip().casefold()
    matches = [
        entry for entry in entries[tab]
        if any(term in str(value or '').casefold() for value in entry.values())
    ]
    return NetworkPage(
        items=[NetworkEntry.model_validate(entry) for entry in matches[offset:offset + limit]],
        counts={key:len(items) for key, items in entries.items()},
        total=len(matches), next_offset=offset + limit if offset + limit < len(matches) else None
    )


@network_page_router.get('/threads/{thread_id}', response_model=NetworkThread)
async def get_network_thread(
    thread_id:UUID, user:CurrentUser, session:Database,
    offset:Annotated[int, Query(ge=0)]=0, limit:Annotated[int, Query(ge=1, le=100)]=40
) -> NetworkThread:
    owned_id = await session.scalar(select(ConversationThread.id).where(
        ConversationThread.id == thread_id, ConversationThread.user_id == user.id
    ))
    if not owned_id:
        raise HTTPException(status_code=404, detail='Conversation thread not found.')
    messages = await ThreadMessage.find(ThreadMessage.conversation_thread_id == owned_id).sort(
        'created_at', 'id'
    ).skip(offset).limit(limit + 1).to_list()
    return NetworkThread(
        id=owned_id, exchanges=[ThreadExchange.model_validate(message) for message in messages[:limit]],
        next_offset=offset + limit if len(messages) > limit else None
    )


@network_page_router.get('/{tab}/{entry_id}', response_model=NetworkDetail)
async def get_network_entry(tab:NetworkKind, entry_id:str, user:CurrentUser, session:Database) -> NetworkDetail:
    threads = await owned_thread_ids(session, user.id)
    if tab == 'conversations' and entry_id not in threads:
        raise HTTPException(status_code=404, detail='Network entry not found.')
    entries = await network_entries(user.id, threads)
    entry = next((item for item in entries[tab] if item['id'] == entry_id), None)
    if not entry:
        raise HTTPException(status_code=404, detail='Network entry not found.')
    detail = NetworkDetail.model_validate(entry)
    if tab == 'conversations':
        detail.thread_ids = [UUID(entry_id)]
        people = {person['address']:person for person in entries['people']}
        detail.contacts = [
            NetworkEntry.model_validate(people.get(address, {'id':address, 'name':address, 'address':address}))
            for address in entry['participants']
        ]
    elif tab == 'organizations':
        detail.contacts = [
            NetworkEntry.model_validate(person) for person in entries['people'] if person['domain'] == entry['domain']
        ]
    else:
        detail.conversations = [
            NetworkEntry.model_validate(conversation) for conversation in entries['conversations']
            if entry['address'] in conversation['participants']
        ]
    return detail
