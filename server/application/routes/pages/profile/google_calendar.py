"""Connect the signed-in user's primary Google Calendar."""
import json
from datetime import datetime, timezone
from secrets import compare_digest, token_urlsafe
from typing import Annotated
from urllib.parse import urlencode
from uuid import UUID

from aiohttp import ClientSession
from fastapi import Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from server.application.routes.pages.profile.get_profile import profile_page_router
from server.application.services.auths.utils import authenticate_user_session
from server.application.services.calendar.google_calendar import (
    GOOGLE_AUTHORIZE_URL, SCOPES, CalendarError, CalendarSettings, calendar_cipher,
    calendar_connection, exchange_token, google_request, pkce_challenge
)
from server.application.services.webhooks.event_log import log_mail
from server.config.database import CacheDatabase, CacheValueType
from server.dependency.dependencies import get_cache_db, get_http_client, get_relational_database, get_wim_private_key
from server.models.relational.channels.google_calendar import GoogleCalendarConnection
from server.models.relational.users.user import Users

DB = Annotated[AsyncSession, Depends(get_relational_database)]
User = Annotated[Users, Depends(authenticate_user_session)]
Cache = Annotated[CacheDatabase, Depends(get_cache_db)]
HTTP = Annotated[ClientSession, Depends(get_http_client)]
Key = Annotated[UUID, Depends(get_wim_private_key)]
COOKIE = 'wim_calendar_state'
CALLBACK = '/profile/calendar/callback'


class CalendarConnectionInfo(BaseModel):
    configured:bool
    connected:bool


class CalendarAuthorization(BaseModel):
    url:str


def calendar_state_key(state:str) -> str:
    return f'calendar:oauth:{state}'


@profile_page_router.get('/calendar', response_model=CalendarConnectionInfo)
async def get_google_calendar(user:User, session:DB) -> CalendarConnectionInfo:
    configured = CalendarSettings.load() is not None
    connected = bool(await calendar_connection(session, user.id)) if configured else False
    return CalendarConnectionInfo(configured=configured, connected=connected)


@profile_page_router.post('/calendar/connect', response_model=CalendarAuthorization)
async def connect_google_calendar(user:User, cache:Cache, response:Response) -> CalendarAuthorization:
    settings = CalendarSettings.load()
    if not settings:
        raise HTTPException(status_code=503, detail='Google Calendar OAuth is not configured.')
    return await begin_calendar_consent(user.id, cache, response, settings)


async def begin_calendar_consent(user_id:UUID, cache:CacheDatabase, response:Response,
                                 settings:CalendarSettings, expected_email:str | None=None) -> CalendarAuthorization:
    state, verifier = token_urlsafe(32), token_urlsafe(48)
    await cache.insert(calendar_state_key(state), json.dumps({
        'user_id':str(user_id), 'verifier':verifier, 'expected_email':expected_email
    }), CacheValueType.VERIFICATION)
    response.set_cookie(COOKIE, state, max_age=600, path=CALLBACK,
                        httponly=True, secure=settings.redirect_uri.startswith('https:'), samesite='lax')
    response.headers['Cache-Control'] = 'no-store'
    params = {
        'client_id':settings.client_id, 'redirect_uri':settings.redirect_uri,
        'response_type':'code', 'scope':' '.join(SCOPES), 'access_type':'offline',
        'prompt':'consent', 'state':state, 'code_challenge':pkce_challenge(verifier),
        'code_challenge_method':'S256'
    }
    if expected_email:
        params['scope'] += ' openid email'
        params['login_hint'] = expected_email
    return CalendarAuthorization(url=f'{GOOGLE_AUTHORIZE_URL}?{urlencode(params)}')


@profile_page_router.get('/calendar/callback', response_class=RedirectResponse)
async def google_calendar_callback(request:Request, session:DB, cache:Cache, http:HTTP, key:Key,
                                   state:str='', code:str='', error:str='') -> RedirectResponse:
    settings = CalendarSettings.load()
    if not settings:
        raise HTTPException(status_code=503, detail='Google Calendar OAuth is not configured.')
    cookie = request.cookies.get(COOKIE, '')
    if not state or not cookie or not compare_digest(state.encode(), cookie.encode()):
        raise HTTPException(status_code=400, detail='The Google Calendar authorization session is invalid.')
    raw = await cache.consume(calendar_state_key(state))
    if not raw:
        raise HTTPException(status_code=400, detail='The Google Calendar authorization session expired.')
    pending = json.loads(raw)

    result = 'denied'
    if not error and code:
        try:
            credentials = await exchange_token(
                http, settings, code=code, code_verifier=pending['verifier'],
                redirect_uri=settings.redirect_uri, grant_type='authorization_code'
            )
            refresh_token = credentials.get('refresh_token')
            scopes = credentials.get('scope', ' '.join(SCOPES))
            if not isinstance(refresh_token, str) or not refresh_token or not isinstance(scopes, str) or not set(SCOPES) <= set(scopes.split()):
                raise CalendarError('Google did not grant the required Calendar permissions.')
            expected_email = pending.get('expected_email')
            if expected_email:
                access = credentials.get('access_token')
                if not isinstance(access, str) or not access:
                    raise CalendarError('Google did not provide a token to verify the account.')
                identity = await google_request(
                    http, 'GET', 'https://openidconnect.googleapis.com/v1/userinfo',
                    headers={'Authorization':f'Bearer {access}'}
                )
                actual_email = identity.get('email')
                if (not isinstance(actual_email, str) or identity.get('email_verified') is not True
                    or actual_email.casefold() != expected_email.casefold()):
                    return calendar_result('wrong_account', settings)
            encrypted = calendar_cipher(key).encrypt(refresh_token.encode())
            await session.execute(insert(GoogleCalendarConnection).values(
                user_id=UUID(pending['user_id']), encrypted_refresh_token=encrypted,
                connected_at=datetime.now(timezone.utc)
            ).on_conflict_do_update(index_elements=[GoogleCalendarConnection.user_id], set_={
                'encrypted_refresh_token':encrypted, 'connected_at':datetime.now(timezone.utc)
            }))
            await session.commit()
            result = 'connected'
        except (CalendarError, ValueError) as failure:
            await session.rollback()
            log_mail('calendar.oauth.failed', failed=True, error=type(failure).__name__)
            result = 'failed'

    return calendar_result(result, settings)


def calendar_result(result:str, settings:CalendarSettings) -> RedirectResponse:
    response = RedirectResponse(f'/mockup/workspace.html#profile?calendar={result}', status_code=303)
    response.delete_cookie(COOKIE, path=CALLBACK, secure=settings.redirect_uri.startswith('https:'), httponly=True)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['Referrer-Policy'] = 'no-referrer'
    return response


@profile_page_router.delete('/calendar', response_model=CalendarConnectionInfo)
async def disconnect_google_calendar(user:User, session:DB) -> CalendarConnectionInfo:
    await session.execute(delete(GoogleCalendarConnection).where(GoogleCalendarConnection.user_id == user.id))
    await session.commit()
    return CalendarConnectionInfo(configured=CalendarSettings.load() is not None, connected=False)
