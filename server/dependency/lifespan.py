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
    AGENT_MAIL_ACCESS_TOKEN,
    OPENAI_API_KEY, 
    CONTEXT_AGENT_MODEL,
    GOOGLE_GEMINI_API_KEY,
    REASONING_AGENT_MODEL
)
from server.config.skills.skill_config import (
    CONTEXT_SKILL_FILE_PATH,
    store_agent_skill_content
)
from server.config.database import (
    RelationalDatabase, 
    CacheDatabase
)
from agents import set_default_openai_key
from server.application.agent.context_agent import create_context_agent
from aiohttp import ClientSession

"""Configuring the lifespan """
@asynccontextmanager
def lifespan(app:FastAPI):
    """Initializing the server's databases"""
    relational_database = RelationalDatabase(
        uri=POSTGRES_URI
    )
    app.state.relational_database = relational_database #setting the app state -> relational database

    cache_database = CacheDatabase(
        redis_host=REDIS_HOST,
        port=PORT
    )
    app.state.cache_db = cache_database

    """Server\'s private attributes"""
    app.state.private_key = PRIVATE_KEY
    app.state.email_engine_id = EMAIL_ENGINE_ID
    app.state.email_engine_token = EMAIL_ENGINE_ACCESS_TOKEN
    app.state.agent_mail_access_token = AGENT_MAIL_ACCESS_TOKEN

    """Server\'s email format config"""
    app.state.email_text = EMAIL_TEXT_CONFIG
    app.state.email_html = EMAIL_HTML_CONFIG

    """Server async http client object"""
    http_client = ClientSession()
    app.state.http_client = http_client

    """Initializing seerver\'s API objects"""
    app.state.agent_mail_api_key = AGENT_MAIL_API_KEY

    """Configuring the server\'s Agent info"""
    #Context Agent
    app.state.context_agent_info = {
        'openai_api_key':OPENAI_API_KEY,
        'context_agent_model':CONTEXT_AGENT_MODEL
    }

    #Reasoning Agent 
    app.state.reasoning_agent_info = {
        'google_gemini_api_key':GOOGLE_GEMINI_API_KEY,
        'reasoning_agent_model':REASONING_AGENT_MODEL
    }

    """Loading in the Agents skill files"""
    #list of the skill paths
    agent_skill_paths = [
        CONTEXT_SKILL_FILE_PATH
    ]

    #Stores agent skills keyed by skill name
    try:
        app.state.agent_skills = store_agent_skill_content(
            agent_skills=agent_skill_paths
        )

    #exceptions raised 
    except FileNotFoundError as error:
        raise error
    except ValueError as error:
        raise error 
    except Exception as error:
        raise error
    

