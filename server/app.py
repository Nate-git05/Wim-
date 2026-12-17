#File for the Wim FastAPI application
import sys
from os import getenv
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

#allowing the app to be launched directly from this file
if __name__ == '__main__' and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from server.dependency.lifespan import lifespan
from server.application.services.mcp.connector import mount_wim_mcp
from server.application.routes.auth.onboard.signup import auth_router
from server.application.routes.auth.onboard import identity, verify
from server.application.routes.auth import login
from server.application.routes.webhooks.email.agent_mail import agentmail_webhook_router
from server.application.routes.webhooks.email.email_engine import email_engine_router
from server.application.routes.pages.home.home_page import home_page_router
from server.application.routes.pages.home.inbox.inbox_page import inbox_page_router
from server.application.routes.pages.network.network import network_page_router
from server.application.routes.pages.objectives.objective_actions import objective_page_router
from server.application.routes.pages.profile.profile_actions import profile_page_router
from server.application.routes.pages.profile import google_calendar
from server.application.routes.pages.tickets.ticket_actions import tickets_page_router
from server.landing.routes.register import landing_router
from server.application.services.webhooks.event_log import log_mail, request_id

"""Mounting the routes for the Wim application"""
app = FastAPI(lifespan=lifespan)


@app.middleware('http')
async def log_webhook_request(request:Request, call_next):
    path = request.url.path
    if not path.startswith('/webhook/'):
        return await call_next(request)
    token = request_id.set(str(uuid4()))
    try:
        log_mail('webhook.started', path=path, method=request.method)
        response = await call_next(request)
        log_mail('webhook.finished', failed=response.status_code >= 400,
                 path=path, status=response.status_code)
        return response
    except Exception as error:
        log_mail('webhook.finished', failed=True, path=path, status=500, error=type(error).__name__)
        raise
    finally:
        request_id.reset(token)


routers = [
    auth_router,
    landing_router,
    agentmail_webhook_router,
    email_engine_router,
    home_page_router,
    inbox_page_router,
    network_page_router,
    objective_page_router,
    profile_page_router,
    tickets_page_router
]

for router in routers:
    app.include_router(router)

# Serve the static mockup from the API origin in development.
mockup_directory = Path(__file__).resolve().parent.parent / 'client' / 'mockup'
if getenv('WIM_ENV', 'dev') == 'dev' and (mockup_directory / 'index.html').is_file():
    @app.get('/', include_in_schema=False)
    async def preview_home() -> RedirectResponse:
        return RedirectResponse('/mockup/')

    app.mount('/mockup', StaticFiles(directory=mockup_directory, html=True), name='mockup')

mount_wim_mcp(app)

if __name__ == '__main__':
    uvicorn.run(app, host='localhost', port=8000, access_log=False)
