"""FastAPI dependencies for incoming AgentMail webhooks."""

from typing import Annotated

from agentmail import AgentMail, MessageReceivedEvent
from fastapi import Depends, HTTPException, Request
from pydantic import ValidationError
from redis.exceptions import RedisError
from svix import Webhook, WebhookVerificationError

from server.application.schemas.webhooks.enums import MessageRecievedTypes
from server.application.schemas.webhooks.models import EmailMessage
from server.config.database import CacheDatabase, CacheValueType
from server.dependency.dependencies import get_agentmail_client, get_cache_db


def _processed_event_key(event_id: str) -> str:
    return f'agentmail:webhook:processed:{event_id}'


async def mark_agent_mail_event_processed(cache_db: CacheDatabase, event_id: str) -> None:
    """Record the event after the consumer successfully processes it."""
    await cache_db.insert(
        key=_processed_event_key(event_id),
        value='processed',
        value_type=CacheValueType.WEBHOOK_EVENT,
    )


async def validate_agent_mail_webhook(
    request: Request,
    agent_mail_client: Annotated[AgentMail, Depends(get_agentmail_client)],
    cache_db: Annotated[CacheDatabase, Depends(get_cache_db)],
    AGENT_MAIL_WEBHOOK_SECRET: Annotated[str, Depends()],
):
    """Validate a received event and skip events already processed."""
    try:
        # Svix signs the raw body, so verify it before parsing the payload.
        headers = request.headers
        raw_data = await request.body()
        webhook = Webhook(AGENT_MAIL_WEBHOOK_SECRET)
        webhook.verify(data=raw_data, headers=headers)

        json_data = await request.json()

        if not isinstance(json_data, dict):
            raise HTTPException(
                status_code=400,
                detail='The webhook request body must be a JSON object.',
            )
        event_type = json_data.get('event_type')
        if not event_type:
            raise HTTPException(
                status_code=400,
                detail='The webhook payload must include an event_type.',
            )
        if event_type != MessageRecievedTypes.RECIEVED.value:
            return None

        received_event = MessageReceivedEvent(**json_data)

        # The event consumer records this key after processing succeeds.
        cache_key = _processed_event_key(received_event.event_id)
        if await cache_db.retrieve(cache_key=cache_key) is not None:
            return None

        if received_event.message.text:
            return received_event

        # Fetch the full message when the webhook has no plain-text body.
        message = agent_mail_client.inboxes.messages.get(
            inbox_id=received_event.message.inbox_id,
            message_id=received_event.message.message_id,
        )
        return EmailMessage(
            event_id=received_event.event_id,
            from_=message.from_,
            inbox_id=message.inbox_id,
            message_id=message.message_id,
            to=message.to,
            subject=received_event.message.subject,
            text=message.text,
            html=message.html,
            extracted_text=message.extracted_text,
            extracted_html=message.extracted_html,
        )
    except WebhookVerificationError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except ValidationError:
        raise HTTPException(
            status_code=400,
            detail='The webhook payload does not match the expected format.',
        )
    except RedisError:
        raise HTTPException(
            status_code=503,
            detail='Unable to check whether this webhook was processed.',
        )
