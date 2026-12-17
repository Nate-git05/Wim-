from datetime import datetime, timezone
from hashlib import sha256
from os import getenv
from secrets import compare_digest, token_urlsafe
from typing import Annotated, Literal
from uuid import UUID, uuid5
from aiohttp import ClientError, ClientSession, ClientTimeout
from fastapi import Depends, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from yarl import URL
from server.application.agent.triage_agent import AgentType, PolicyAgentMessage, PolicyProposal, TriageAgent
from server.application.routes.pages.profile.get_profile import profile_page_router
from server.application.routes.pages.profile.google_calendar import begin_calendar_consent
from server.application.schemas.pages.profile.models import ConnectedMailbox, ConnectMailbox, MailboxAuthorization, MailboxPolicyPrompts, PendingMailbox
from server.application.services.auths.utils import authenticate_user_session
from server.application.services.calendar.google_calendar import CalendarSettings
from server.application.services.pages.utils import CONSUMER_EMAIL_DOMAINS
from server.application.services.webhooks.agentmail_utils import get_or_create_organization
from server.config.database import CacheDatabase, CacheValueType
from server.dependency.dependencies import get_agent_skills, get_cache_db, get_email_engine_info, get_http_client, get_relational_database, get_triage_agent
from server.models.graph.channels.emails.email_channel import EmailChannel
from server.models.graph.users.user_channel import Channels
from server.models.relational.channels.email.user_email import UserEmail
from server.models.relational.policies.email.accepting_policy import EmailAcceptingPolicy
from server.models.relational.policies.email.responding_policy import EmailRespondingPolicy
from server.models.relational.users.user import Users

MAILBOX_SETUP_COOKIE = 'wim_mailbox_setup'
MAILBOX_CALLBACK = '/profile/emails/callback'


def pending_mailbox_key(token:str) -> str:
    return f'profile:emailengine:oauth:{sha256(token.encode()).hexdigest()}'


async def email_engine_request(client:ClientSession, settings:dict, method:str, path:str, **kwargs) -> dict:
    base_url = settings.get('email_engine_url')
    access_token = settings.get('email_engine_access_token')
    if not base_url or not access_token:
        raise HTTPException(status_code=503, detail='EmailEngine is not configured.')
    try:
        async with client.request(
            method, f'{base_url.rstrip("/")}{path}',
            headers={'Authorization':f'Bearer {access_token}'},
            allow_redirects=False, timeout=ClientTimeout(total=15), **kwargs
        ) as response:
            if response.status == 404 and method == 'GET':
                raise HTTPException(status_code=409, detail='Finish authorizing your mailbox in EmailEngine.')
            if not 200 <= response.status < 300:
                raise HTTPException(status_code=502, detail='EmailEngine could not complete the request.')
            result = await response.json()
    except (ClientError, TimeoutError, ValueError) as error:
        raise HTTPException(status_code=502, detail='Could not read the EmailEngine response.') from error
    if not isinstance(result, dict):
        raise HTTPException(status_code=502, detail='EmailEngine returned an invalid response.')
    return result


@profile_page_router.post('/emails/connect', response_model=MailboxAuthorization)
async def connect_email(
    mailbox:ConnectMailbox,
    response:Response,
    user:Annotated[Users, Depends(authenticate_user_session)],
    session:Annotated[AsyncSession, Depends(get_relational_database)],
    cache:Annotated[CacheDatabase, Depends(get_cache_db)],
    client:Annotated[ClientSession, Depends(get_http_client)],
    settings:Annotated[dict, Depends(get_email_engine_info)]
) -> MailboxAuthorization:
    provider = getenv('WIM_EMAIL_ENGINE_OAUTH2_APP_ID')
    callback = URL(getenv('WIM_EMAIL_ENGINE_CALLBACK_URL', ''))
    if not provider or provider == 'imap' or callback.scheme not in {'http', 'https'} or not callback.host:
        raise HTTPException(status_code=503, detail='EmailEngine OAuth2 is not configured.')

    email = mailbox.email.casefold()
    existing = await session.scalar(select(UserEmail.id).where(
        func.lower(UserEmail.email_address) == email
    ).limit(1))
    if existing is not None:
        raise HTTPException(status_code=409, detail='This email address is already connected.')
    # Use the same account ID on retries. Incoming webhooks use it to find this mailbox.
    account_id = uuid5(user.id, email)
    token = token_urlsafe(32)
    pending = PendingMailbox(
        user_id=user.id, account_id=account_id, email=mailbox.email, provider=provider,
        connect_calendar=mailbox.connect_calendar, return_to_profile=mailbox.return_to_profile
    )
    result = await email_engine_request(
        client, settings, 'POST', '/v1/authentication/form',
        json={
            'account':str(account_id),
            'email':mailbox.email,
            'expectedEmail':mailbox.email,
            'type':provider,
            'redirectUrl':str(callback.update_query(connection=token))
        }
    )
    try:
        authorization = MailboxAuthorization.model_validate(result)
    except ValidationError as error:
        raise HTTPException(status_code=502, detail='EmailEngine returned an invalid authorization URL.') from error
    await cache.insert(pending_mailbox_key(token), pending.model_dump_json(), CacheValueType.VERIFICATION)
    if pending.connect_calendar:
        response.set_cookie(MAILBOX_SETUP_COOKIE, token, max_age=600, path=MAILBOX_CALLBACK,
                            httponly=True, secure=callback.scheme == 'https', samesite='lax')
    return authorization


@profile_page_router.get('/emails/callback', response_model=ConnectedMailbox)
async def complete_email_connection(
    request:Request,
    account:UUID,
    connection:Annotated[str, Query(min_length=43, max_length=43)],
    state:Literal['new', 'existing'],
    session:Annotated[AsyncSession, Depends(get_relational_database)],
    cache:Annotated[CacheDatabase, Depends(get_cache_db)],
    client:Annotated[ClientSession, Depends(get_http_client)],
    settings:Annotated[dict, Depends(get_email_engine_info)]
) -> ConnectedMailbox | RedirectResponse:
    # Browser redirects carry the expiring connection token instead of a Wim bearer token.
    raw = await cache.retrieve(pending_mailbox_key(connection))
    if raw is None:
        raise HTTPException(status_code=400, detail='This mailbox connection expired. Start again from Profile.')
    pending = PendingMailbox.model_validate_json(raw)
    if account != pending.account_id:
        raise HTTPException(status_code=400, detail='The mailbox does not match this connection.')

    result = await email_engine_request(client, settings, 'GET', f'/v1/account/{account}')
    email = result.get('email')
    oauth = result.get('oauth2')
    provider = result.get('app')
    if provider is None and isinstance(oauth, dict):
        provider = oauth.get('provider')
    if (
        result.get('account') != str(account) or not isinstance(email, str)
        or email.strip().casefold() != pending.email.casefold()
        or provider != pending.provider
        or result.get('state') not in ('init', 'connecting', 'syncing', 'connected')
    ):
        raise HTTPException(status_code=409, detail='EmailEngine has not authorized the requested OAuth2 mailbox.')

    async with session.begin():
        # Serialize callbacks for the same user and keep retries safe if the browser reloads.
        owner = await session.scalar(select(Users.id).where(Users.id == pending.user_id).with_for_update())
        if owner is None:
            raise HTTPException(status_code=404, detail='The profile no longer exists.')
        # Two pending connections for the same address must not both claim it.
        await session.execute(select(func.pg_advisory_xact_lock(func.hashtext(pending.email.casefold()))))
        mailbox = await session.get(UserEmail, account)
        if mailbox and (mailbox.user_id != owner or mailbox.email_address.casefold() != pending.email.casefold()):
            raise HTTPException(status_code=409, detail='This EmailEngine account belongs to another connection.')
        if mailbox is None:
            mailbox = await save_connected_mailbox(session, pending, email.strip())
        connected = ConnectedMailbox(account_id=account, email=mailbox.email_address, state=result['state'])

    if pending.connect_calendar:
        calendar_settings = CalendarSettings.load()
        response = RedirectResponse('/mockup/workspace.html#profile?email=connected&calendar=unavailable', status_code=303)
        cookie = request.cookies.get(MAILBOX_SETUP_COOKIE, '')
        if (calendar_settings and compare_digest(cookie.encode(), connection.encode())
            and await cache.consume(pending_mailbox_key(connection))):
            authorization = await begin_calendar_consent(
                owner, cache, response, calendar_settings, expected_email=connected.email
            )
            response.headers['location'] = authorization.url
        response.delete_cookie(MAILBOX_SETUP_COOKIE, path=MAILBOX_CALLBACK)
        response.headers['Cache-Control'] = 'no-store'
        response.headers['Referrer-Policy'] = 'no-referrer'
        return response
    if pending.return_to_profile:
        return RedirectResponse('/mockup/workspace.html#profile?email=connected', status_code=303,
                                headers={'Cache-Control':'no-store', 'Referrer-Policy':'no-referrer'})
    return connected


async def save_connected_mailbox(session:AsyncSession, pending:PendingMailbox, email:str) -> UserEmail:
    existing = await session.scalar(select(UserEmail.id).where(
        func.lower(UserEmail.email_address) == pending.email.casefold()
    ).limit(1))
    if existing is not None:
        raise HTTPException(status_code=409, detail='This email address is already connected.')

    now = datetime.now(timezone.utc)
    mailbox = UserEmail(id=pending.account_id, user_id=pending.user_id, email_address=email, connected_at=now)
    session.add(mailbox)
    await session.flush()

    channels = await Channels.nodes.get_or_none(user_id=str(pending.user_id))
    if channels is None:
        raise HTTPException(status_code=409, detail='Complete your Wim profile before connecting a mailbox.')
    channel = await EmailChannel.nodes.get_or_none(email_address=email)
    if channel is None:
        channel = EmailChannel(address_id=str(pending.account_id), email_address=email, created_at=now)
    channel.validated = True
    channel.validated_at = now
    await channel.save()
    if not await channels.email.is_connected(channel):
        await channels.email.connect(channel)

    domain = email.rsplit('@', 1)[1].lower()
    if domain not in CONSUMER_EMAIL_DOMAINS:
        await session.execute(select(func.pg_advisory_xact_lock(func.hashtext(f'organization:{domain}'))))
        organization = await get_or_create_organization(domain)
        if not await organization.organization_emails.is_connected(channel):
            await organization.organization_emails.connect(channel)
    return mailbox


@profile_page_router.put('/emails/{account_id}/policies', response_model=PolicyProposal)
async def configure_mailbox_policies(
    account_id:UUID,
    prompts:MailboxPolicyPrompts,
    user:Annotated[Users, Depends(authenticate_user_session)],
    session:Annotated[AsyncSession, Depends(get_relational_database)],
    agent:Annotated[TriageAgent, Depends(get_triage_agent)],
    skills:Annotated[dict, Depends(get_agent_skills)]
) -> PolicyProposal:
    mailbox_query = select(UserEmail).where(UserEmail.id == account_id, UserEmail.user_id == user.id)
    if await session.scalar(mailbox_query) is None:
        raise HTTPException(status_code=404, detail='Connected mailbox not found.')

    # Generate both policies from the authenticated user's preferences.
    proposal = await agent.create_run_policy_agent(
        policy_message=PolicyAgentMessage(
            accepting_preferences=prompts.accepting_prompt,
            responding_preference=prompts.responding_prompt
        ),
        agent_type=AgentType.POLICY,
        skills_dict=skills
    )

    # Lock the mailbox while saving both policies so concurrent updates cannot create duplicates.
    mailbox = await session.scalar(mailbox_query.with_for_update())
    if mailbox is None:
        raise HTTPException(status_code=404, detail='Connected mailbox not found.')

    accepting = await session.scalar(select(EmailAcceptingPolicy).where(
        EmailAcceptingPolicy.user_address_id == mailbox.id,
        EmailAcceptingPolicy.user_id == user.id
    ))
    responding = await session.scalar(select(EmailRespondingPolicy).where(
        EmailRespondingPolicy.user_id_address == mailbox.id,
        EmailRespondingPolicy.user_id == user.id
    ))
    now = datetime.now(timezone.utc)
    if accepting is None:
        accepting = EmailAcceptingPolicy(
            user_id=user.id, user_address_id=mailbox.id, policy_address=mailbox.email_address, created_at=now
        )
        session.add(accepting)
    if responding is None:
        responding = EmailRespondingPolicy(user_id=user.id, user_id_address=mailbox.id, created_at=now)
        session.add(responding)

    for policy, generated in ((accepting, proposal.accepting_policy), (responding, proposal.responding_policy)):
        policy.name = generated.name
        policy.description = generated.description
        policy.instructions = generated.instructions
        policy.updated_at = now
    await session.commit()
    return proposal
