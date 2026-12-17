"""Google OAuth, free/busy, and scheduling for a user's primary calendar."""
import base64
import hashlib
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlparse
from uuid import UUID

from aiohttp import ClientError, ClientSession, ClientTimeout
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from server.models.relational.channels.google_calendar import GoogleCalendarConnection

SCOPES = (
    'https://www.googleapis.com/auth/calendar.events.freebusy',
    'https://www.googleapis.com/auth/calendar.events.owned',
)
TOKEN_URL = 'https://oauth2.googleapis.com/token'
CALENDAR_URL = 'https://www.googleapis.com/calendar/v3'
GOOGLE_AUTHORIZE_URL = 'https://accounts.google.com/o/oauth2/v2/auth'


@dataclass(frozen=True, repr=False)
class CalendarSettings:
    client_id:str
    client_secret:str
    redirect_uri:str

    @classmethod
    def load(cls):
        client_id = os.getenv('WIM_GOOGLE_CALENDAR_CLIENT_ID')
        secret = os.getenv('WIM_GOOGLE_CALENDAR_CLIENT_SECRET')
        redirect = os.getenv('WIM_GOOGLE_CALENDAR_REDIRECT_URI')
        if not client_id or not secret or not redirect:
            return None
        uri = urlparse(redirect)
        if (
            uri.path != '/profile/calendar/callback' or uri.query or uri.fragment or not uri.hostname
            or (uri.scheme != 'https' and not (uri.scheme == 'http' and uri.hostname in {'localhost', '127.0.0.1'}))
        ):
            return None
        return cls(client_id, secret, redirect)


class CalendarError(Exception):
    def __init__(self, message:str, status:int | None=None):
        super().__init__(message)
        self.status = status


def calendar_cipher(private_key:UUID) -> Fernet:
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
               info=b'wim/google-calendar/refresh-token/v1').derive(private_key.bytes)
    return Fernet(base64.urlsafe_b64encode(key))


def pkce_challenge(verifier:str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()


def time_slot(start:str, end:str) -> tuple[datetime, datetime]:
    try:
        starts, ends = datetime.fromisoformat(start), datetime.fromisoformat(end)
        if starts.utcoffset() is None or ends.utcoffset() is None or ends <= starts:
            raise ValueError
    except ValueError as error:
        raise CalendarError('Provide a start and end in ISO 8601 with an explicit time zone offset.') from error
    return starts.astimezone(timezone.utc), ends.astimezone(timezone.utc)


async def calendar_connection(session:AsyncSession, user_id:UUID, *, lock:bool=False):
    query = select(GoogleCalendarConnection).where(GoogleCalendarConnection.user_id == user_id)
    return await session.scalar(query.with_for_update() if lock else query)


async def calendar_tool_arguments(session:AsyncSession, user_id:UUID, thread_id:str | None=None) -> dict:
    if not CalendarSettings.load() or not await calendar_connection(session, user_id):
        return {}
    arguments = {'check_calendar_availability':{'user_id':user_id}}
    if thread_id:
        arguments['book_calendar_event'] = {'user_id':user_id, 'thread_id':thread_id}
    return arguments


async def google_request(http:ClientSession, method:str, url:str, **kwargs) -> dict:
    try:
        async with http.request(method, url, timeout=ClientTimeout(total=12), allow_redirects=False, **kwargs) as response:
            if not 200 <= response.status < 300:
                raise CalendarError('Google Calendar could not complete the request.', response.status)
            payload = await response.json()
    except (ClientError, TimeoutError, ValueError) as error:
        raise CalendarError('Google Calendar is unavailable right now.') from error
    if not isinstance(payload, dict):
        raise CalendarError('Google Calendar returned an unexpected response.')
    return payload


async def exchange_token(http:ClientSession, settings:CalendarSettings, **fields) -> dict:
    return await google_request(http,'POST',TOKEN_URL,data={
        'client_id':settings.client_id, 'client_secret':settings.client_secret, **fields
    })


async def access_token(http:ClientSession, settings:CalendarSettings, cipher:Fernet,
                       connection:GoogleCalendarConnection) -> str:
    try:
        refresh = cipher.decrypt(connection.encrypted_refresh_token).decode()
    except InvalidToken as error:
        raise CalendarError('Reconnect Google Calendar to restore access.') from error
    result = await exchange_token(http, settings, grant_type='refresh_token', refresh_token=refresh)
    token = result.get('access_token')
    if not isinstance(token, str) or not token:
        raise CalendarError('Google Calendar did not provide an access token.')
    return token


async def is_available(http:ClientSession, token:str, start:datetime, end:datetime) -> bool:
    response = await google_request(http,'POST',f'{CALENDAR_URL}/freeBusy',
        headers={'Authorization':f'Bearer {token}'}, json={
            'timeMin':start.isoformat(), 'timeMax':end.isoformat(), 'items':[{'id':'primary'}]
        })
    calendars = response.get('calendars')
    primary = calendars.get('primary') if isinstance(calendars, dict) else None
    if primary is None and isinstance(calendars, dict) and len(calendars) == 1:
        primary = next(iter(calendars.values()))
    if not isinstance(primary, dict) or primary.get('errors') or not isinstance(primary.get('busy'), list):
        raise CalendarError('Google could not verify availability for this calendar.')
    return not primary['busy']


async def book_event(http:ClientSession, token:str, user_id:UUID, thread_id:str,
                     title:str, start:datetime, end:datetime) -> dict:
    title = title.strip()
    if not title:
        raise CalendarError('Provide a short meeting title.')
    if start <= datetime.now(timezone.utc):
        raise CalendarError('Only future appointments can be booked.')
    # Hexadecimal IDs satisfy Google's event ID rules and make retried bookings repeatable.
    event_id = hashlib.sha256(f'{user_id}:{thread_id}:{start.isoformat()}:{end.isoformat()}'.encode()).hexdigest()
    headers = {'Authorization':f'Bearer {token}'}
    endpoint = f'{CALENDAR_URL}/calendars/primary/events'
    try:
        await google_request(http,'GET',f'{endpoint}/{event_id}',headers=headers)
        return {'status':'booked','event_id':event_id}
    except CalendarError as error:
        if error.status != 404:
            raise
    if not await is_available(http, token, start, end):
        return {'status':'conflict'}
    try:
        await google_request(http,'POST',endpoint,headers=headers,json={
            'id':event_id,'summary':title[:200],
            'start':{'dateTime':start.isoformat()}, 'end':{'dateTime':end.isoformat()}
        })
    except CalendarError as error:
        if error.status != 409:
            raise
        await google_request(http,'GET',f'{endpoint}/{event_id}',headers=headers)
    return {'status':'booked','event_id':event_id}
