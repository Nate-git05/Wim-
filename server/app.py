#File for the Wim FastAPI application
import sys
from pathlib import Path

from fastapi import FastAPI
import uvicorn

#allowing the app to be launched directly from this file
if __name__ == '__main__' and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from server.dependency.lifespan import lifespan
from server.application.routes.auth.onboard.signup import auth_router
from server.application.routes.auth.onboard import identity, verify
from server.application.routes.auth import login
from server.application.routes.webhooks.email.agent_mail import agentmail_webhook_router
from server.application.routes.webhooks.email.email_engine import email_engine_router
from server.application.routes.pages.home.home_page import home_page_router
from server.application.routes.pages.objectives.objective_actions import objective_page_router
from server.application.routes.pages.profile.get_profile import profile_page_router
from server.application.routes.pages.tickets.ticket_actions import tickets_page_router
from server.landing.routes.register import landing_router

"""Mounting the routes for the Wim application"""
app = FastAPI(lifespan=lifespan)
routers = [
    auth_router,
    landing_router,
    agentmail_webhook_router,
    email_engine_router,
    home_page_router,
    objective_page_router,
    profile_page_router,
    tickets_page_router
]

for router in routers:
    app.include_router(router)

if __name__ == '__main__':
    uvicorn.run(app, host='localhost', port=8000)
