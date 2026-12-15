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
    EMAIL_ENGINE_URL,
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
    MONGO_PORT,
    EMAIL_ENGINE_PRIVATE_KEY
)
from server.config.skills.skill_config import (
    CONTEXT_SKILL_FILE_PATH,
    TICKET_SKILL_FILE_PATH,
    POLICY_SKILL_FILE_PATH,
    EMAIL_TOOLS_SKILL_FILE_PATH,
    REASONING_CONTEXT_SKILL_FILE_PATH,
    REASONING_TICKET_SKILL_FILE_PATH,
    REASONING_OBJECTIVE_SKILL_FILE_PATH,
    read_agent_skill,
    store_agent_skill_content
)
from server.config.database import (
    APIWrapper,
    RelationalDatabase, 
    CacheDatabase,
    InterventionQueues
)
from server.config.skills.tools_config import configure_tools
from server.application.agent.tools.schemas.email.reply_schema import (
    REPLY_TO_EMAIL_SCHEMA,
    REPLY_TO_AGENTMAIL_EMAIL_SCHEMA
)
from server.application.agent.tools.schemas.email.initiate_schema import (
    INITIATE_EMAIL_SCHEMA,
    INITIATE_AGENTMAIL_EMAIL_SCHEMA
)
from server.application.agent.tools.schemas.email.intervene_schema import INTERVENE_EMAIL_SCHEMA
from server.application.agent.tools.schemas.email.completion_schema import (
    COMPLETE_EMAIL_SCHEMA,
    COMPLETE_AGENTMAIL_EMAIL_SCHEMA
)
from server.models.document.conversations.conversation_thread import ThreadMessage
from server.models.document.conversations.conversation_progress import ConversationProgress
from server.models.document.intervene.intervene import Intervene
from neomodel.config import get_config
from aiohttp import ClientSession
from agents import set_default_openai_key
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
            database=mongo_client.get_default_database(default='wim'),
            document_models=[ThreadMessage, ConversationProgress, Intervene]
        )
    except Exception:
        raise Exception('Unable initialize MongoDB database connection')
    
    """Server\'s private attributes"""
    app.state.private_key = PRIVATE_KEY
    app.state.email_engine_id = EMAIL_ENGINE_ID
    app.state.email_engine_token = EMAIL_ENGINE_ACCESS_TOKEN
    app.state.email_engine_url = EMAIL_ENGINE_URL
    app.state.agent_mail_access_token = AGENT_MAIL_ACCESS_TOKEN
    app.state.default_domain = DOMAIN_NAME
    app.state.email_engine_private_key = EMAIL_ENGINE_PRIVATE_KEY

    """Server\'s email format config"""
    app.state.email_text = EMAIL_TEXT_CONFIG
    app.state.email_html = EMAIL_HTML_CONFIG

    """Server async http client object"""
    http_client = ClientSession()
    app.state.http_client = http_client

    """Initializing seerver\'s API objects"""
    app.state.agent_mail_api_key = AGENT_MAIL_API_KEY
    app.state.agent_mail_client = APIWrapper.initialize_agent_mail(AGENT_MAIL_API_KEY)
    app.state.intervention_queues = InterventionQueues()
    app.state.agent_tools = await configure_tools(
        session_factory=relational_database.async_session,
        http_client=http_client,
        email_engine_url=EMAIL_ENGINE_URL,
        email_engine_access_token=EMAIL_ENGINE_ACCESS_TOKEN,
        agent_mail_client=app.state.agent_mail_client,
        intervention_queues=app.state.intervention_queues,
        cache_db=cache_database
    )
    #loading the tool schemas for the Gemini Interactions API
    app.state.agent_tool_schemas = [
        REPLY_TO_EMAIL_SCHEMA,
        REPLY_TO_AGENTMAIL_EMAIL_SCHEMA,
        INITIATE_EMAIL_SCHEMA,
        INITIATE_AGENTMAIL_EMAIL_SCHEMA,
        INTERVENE_EMAIL_SCHEMA,
        COMPLETE_EMAIL_SCHEMA,
        COMPLETE_AGENTMAIL_EMAIL_SCHEMA
    ]

    """Configuring the server\'s Agent info"""
    #Triage Agent
    set_default_openai_key(OPENAI_API_KEY)
    app.state.triage_agent_model = CONTEXT_AGENT_MODEL

    #Reasoning Agent 
    app.state.reasoning_agent_info = {
        'google_gemini_api_key':GOOGLE_GEMINI_API_KEY,
        'reasoning_agent_model':REASONING_AGENT_MODEL
    }

    """Loading in the Agents skill files"""
    #list of the skill paths
    agent_skill_paths = [
        CONTEXT_SKILL_FILE_PATH,
        TICKET_SKILL_FILE_PATH,
        POLICY_SKILL_FILE_PATH
    ]

    #Stores agent skills keyed by skill name
    try:
        app.state.agent_skills = store_agent_skill_content(
            agent_skills=agent_skill_paths
        )
        app.state.reasoning_skills = {
            'context':read_agent_skill(REASONING_CONTEXT_SKILL_FILE_PATH),
            'ticket':read_agent_skill(REASONING_TICKET_SKILL_FILE_PATH),
            'objective':read_agent_skill(REASONING_OBJECTIVE_SKILL_FILE_PATH),
            'email_tools':read_agent_skill(EMAIL_TOOLS_SKILL_FILE_PATH)
        }
        yield
    finally:
        await http_client.close()
        await mongo_client.close()
        await cache_database.close_cache()
        await relational_database.dispose_engine()
