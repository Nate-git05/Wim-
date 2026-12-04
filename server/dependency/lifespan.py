#File for the application lifespan -> loads application attributes 
from fastapi import FastAPI
from contextlib import asynccontextmanager
from server.config.configuration import (
    PRIVATE_KEY, 
    POSTGRES_URI,
    REDIS_HOST, 
    PORT,
    EMAIL_ENGINE_ACCESS_TOKEN,
    EMAIL_ENGINE_ID,
    EMAIL_TEXT_CONFIG,
    EMAIL_HTML_CONFIG, 
    AGENT_MAIL_API_KEY,
    AGENT_MAIL_ACCESS_TOKEN
)
from server.config.database import (
    RelationalDatabase, 
    CacheDatabase
)
from aiohttp import ClientSession

"""Configuring the lifespan """
@asynccontextmanager
def lifespan(app:FastAPI):
    #Server's databases 
    relational_database = RelationalDatabase(
        uri=POSTGRES_URI
    )
    app.state.relational_database = relational_database #setting the app state -> relational database

    cache_database = CacheDatabase(
        redis_host=REDIS_HOST,
        port=PORT
    )
    app.state.cache_db = cache_database

    #Server's private attributes 
    app.state.private_key = PRIVATE_KEY
    app.state.email_engine_id = EMAIL_ENGINE_ID
    app.state.email_engine_token = EMAIL_ENGINE_ACCESS_TOKEN
    app.state.agent_mail_access_token = AGENT_MAIL_ACCESS_TOKEN

    #Server's email configuration 
    app.state.email_text = EMAIL_TEXT_CONFIG
    app.state.email_html = EMAIL_HTML_CONFIG

    #Server's async http client 
    http_client = ClientSession()
    app.state.http_client = http_client

    #Server's API information
    app.state.agent_mail_api_key = AGENT_MAIL_API_KEY

