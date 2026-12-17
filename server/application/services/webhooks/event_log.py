"""Operational email logs without message contents, addresses, or credentials."""
import json
import logging
from contextvars import ContextVar
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

logger = logging.getLogger('wim.mail')
request_id:ContextVar[str | None] = ContextVar('mail_webhook_request_id', default=None)


def configure_mail_logging() -> None:
    if logger.handlers:
        return
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.addHandler(logging.StreamHandler())
    directory = Path(__file__).resolve().parents[3] / 'logs'
    try:
        directory.mkdir(exist_ok=True)
        logger.addHandler(RotatingFileHandler(
            directory / 'webhooks.log', maxBytes=2_000_000, backupCount=3, encoding='utf-8'
        ))
    except OSError:
        logger.warning('Mail log file unavailable. Logging to the server console.')


def log_mail(event:str, *, failed:bool=False, **fields) -> None:
    entry = {'time':datetime.now(timezone.utc).isoformat(),
             'event':event, 'request_id':request_id.get(), **fields}
    logger.log(logging.WARNING if failed else logging.INFO, '%s', json.dumps(entry, default=str))
