import json
from uuid import UUID

from server.application.services.calendar.google_calendar import (
    CalendarError, access_token, book_event, calendar_cipher, calendar_connection, is_available, time_slot
)
from server.application.services.webhooks.event_log import log_mail


def configure_calendar_tools(session_factory, http_client, settings, private_key:UUID) -> dict:
    cipher = calendar_cipher(private_key)

    async def check_calendar_availability(start:str, end:str, *, user_id:UUID) -> str:
        try:
            begins, ends = time_slot(start, end)
            async with session_factory() as session:
                connection = await calendar_connection(session, user_id)
                if not connection:
                    return json.dumps({'status':'disconnected'})
                token = await access_token(http_client, settings, cipher, connection)
            free = await is_available(http_client, token, begins, ends)
            result = {'status':'available' if free else 'conflict'}
        except CalendarError as error:
            log_mail('calendar.availability.failed', failed=True, user_id=user_id, provider_status=error.status)
            result = {'status':'unavailable', 'detail':str(error)}
        return json.dumps(result)

    async def book_calendar_event(start:str, end:str, title:str, *, user_id:UUID, thread_id:str) -> str:
        try:
            begins, ends = time_slot(start, end)
            # Serialize Wim bookings for this owner across workers while rechecking and saving.
            async with session_factory() as session, session.begin():
                connection = await calendar_connection(session, user_id, lock=True)
                if not connection:
                    return json.dumps({'status':'disconnected'})
                token = await access_token(http_client, settings, cipher, connection)
                result = await book_event(http_client, token, user_id, thread_id, title, begins, ends)
            log_mail('calendar.booking', user_id=user_id, thread_id=thread_id, status=result['status'])
        except CalendarError as error:
            log_mail('calendar.booking.failed', failed=True, user_id=user_id, thread_id=thread_id,
                     provider_status=error.status)
            result = {'status':'unavailable', 'detail':str(error)}
        return json.dumps(result)

    return {
        'check_calendar_availability':check_calendar_availability,
        'book_calendar_event':book_calendar_event
    }
