#File for the application dependency getters
from fastapi.requests import Request
from fastapi import Depends
from server.application.agent.context_agent import (
    create_context_agent
)
from server.config.database import (
    RelationalDatabase,
    APIWrapper
)
from agents import set_default_openai_key
from uuid import UUID
from typing import Annotated

"""Configuring the Wim's dependency getters"""
#database dependencies 
async def get_relational_database(request:Request):
    try:
        relational_database:RelationalDatabase = request.app.state.relational_database

        async with relational_database.async_session() as session:
            yield session #returns generator -> depends handles 
    except Exception as error:
        raise error 
    
def get_cache_db(request:Request):
    return request.app.state.cache_db

#Configuration dependencies 
def get_wim_private_key(request:Request):
    private_key_str = request.app.state.private_key

    #casting key str -> uuid
    try:
        private_key = UUID(private_key_str)
    except Exception as error:
        raise error

    return private_key #returns key -> route 

def get_email_engine_info(request:Request):
    email_engine_id = request.app.state.email_engine_id 
    email_engine_token = request.app.state.email_engine_token

    #return dict of email engine info 
    return {
        'email_engine_id':email_engine_id,
        'email_engine_access_token':email_engine_token
    }

def get_http_client(request:Request):
    return request.app.state.http_client #returns async http client 

def get_agent_mail_access_token(request:Request):
    return request.app.state.agent_mail_access_token

#Dependency for the server's email HTML/TEXT
def get_email_configuration(request:Request):
    email_text = request.app.state.email_text
    email_html = request.app.state.email_html

    #returns info as dict 
    return {
        'email_text':email_text,
        'email_html':email_html
    }

#Dependecy getter for API info
def get_agentmail_client(request:Request):
    AGENT_MAIL_API_KEY = request.app.state.agent_mail_api_key
    agent_mail_client = APIWrapper().initialize_agent_mail(
        api_key=AGENT_MAIL_API_KEY
    )

    return agent_mail_client #returns agent mail client

"""Configuring Wim AI agents"""
#retrieves agent skills 
def get_agent_skills(request:Request):
    return request.app.state.agent_skills

#retrieves the context agent object
def get_context_agent(request:Request,
                      agent_skills:Annotated[dict, Depends(get_agent_skills)]):
    context_agent_info:dict = request.app.state.context_agent_info  #retrieving context agent info 
    try:
        set_default_openai_key(context_agent_info.get('')) #setting OpenAI api key in memory 

        #initializing the context agent 
        context_agent = create_context_agent(
            SKILL_CONTENT=agent_skills.get('context'),
            MODEL_NAME=context_agent_info.get('context_agent_model')
        )

        return context_agent
    #exception raised -> setting api key in memory 
    except Exception as error:
        raise error