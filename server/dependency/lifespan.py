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
    DOMAIN_NAME,
    EMAIL_TEXT_CONFIG,
    EMAIL_HTML_CONFIG, 
    AGENT_MAIL_API_KEY,
    AGENT_MAIL_ACCESS_TOKEN,
    OPENAI_API_KEY, 
    CONTEXT_AGENT_MODEL,
    GOOGLE_GEMINI_API_KEY,
    REASONING_AGENT_MODEL,
    NEO4J_URI,
    MAX_CONNECTIONS_POOL_SIZE, 
    MONGO_DB_URI, 
    MONGO_PORT
)
from server.config.skills.skill_config import (
    CONTEXT_SKILL_FILE_PATH,
    store_agent_skill_content
)
from server.config.database import (
    RelationalDatabase, 
    CacheDatabase
)
from neomodel.config import get_config
from aiohttp import ClientSession
from pymongo import AsyncMongoClient
import beanie

"""Configuring the lifespan """
@asynccontextmanager
async def lifespan(app:FastAPI):
    """Initializing the server's databases"""
    #relational database -> Postgres
    relational_database = RelationalDatabase(
        uri=POSTGRES_URI
    )
    app.state.relational_database = relational_database #setting the app state -> relational database

    #cache database -> Redis
    cache_database = CacheDatabase(
        redis_host=REDIS_HOST,
        port=PORT
    )
    app.state.cache_db = cache_database

    #graph database -> Neo4j
    config = get_config()
    config.database_url = NEO4J_URI #configuring neo4j uri
    config.max_connection_pool_size = MAX_CONNECTIONS_POOL_SIZE

    #document database -> MongoDB
    try:
        mongo_client = AsyncMongoClient(
            host=MONGO_DB_URI,
            port=MONGO_PORT
        )
        await beanie.init_beanie(
            database=mongo_client,
            document_models=[]
        )
    except Exception:
        raise Exception('Unable initialize MongoDB database connection')
    
    """Server\'s private attributes"""
    app.state.private_key = PRIVATE_KEY
    app.state.email_engine_id = EMAIL_ENGINE_ID
    app.state.email_engine_token = EMAIL_ENGINE_ACCESS_TOKEN
    app.state.agent_mail_access_token = AGENT_MAIL_ACCESS_TOKEN
    app.state.default_domain = DOMAIN_NAME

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
    app.state.triage_agents_info = {
        'openai_api_key':OPENAI_API_KEY,
        'triage_agent_model':CONTEXT_AGENT_MODEL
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
