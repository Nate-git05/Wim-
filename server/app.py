#File for the Wim FastAPI application
from fastapi import FastAPI
from server.dependency.lifespan import lifespan
from server.application.routes.auth.onboard.signup import auth_router
from server.application.routes.auth.onboard import identity, verify
from server.application.routes.auth import login
from server.application.routes.webhooks.email.agent_mail import agentmail_webhook_router
from server.application.routes.webhooks.email.email_engine import email_engine_router
from server.application.routes.pages.objectives.objective_actions import objective_page_router
from server.landing.routes.register import landing_router

"""Mounting the routes for the Wim application"""
app = FastAPI(lifespan=lifespan)
app.include_router(auth_router)
app.include_router(landing_router)
app.include_router(agentmail_webhook_router)
app.include_router(email_engine_router)
app.include_router(objective_page_router)
