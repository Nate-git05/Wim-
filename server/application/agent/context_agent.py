#File for the context agent
import asyncio
import pathlib
from agents import Agent
from agents.run import Runner
from pydantic import BaseModel
from enum import StrEnum
from server.config.skills.skill_config import read_agent_skill

"""Enums for the conversation context"""
#Enum for the intent of the message
class MessageIntent(StrEnum):
    SCHEDULING = "scheduling"
    NEGOTIATION = "negotiation"
    CANCELLATION = "cancellation"
    INQUIRY = "inquiry"
    INFORMATIONAL = "informational"
    UNKNOWN = "unknown"

"""Model for context for thread/message sent to agent"""
class ConversationContext(BaseModel):
    #attributes of the model 
    message_intent:MessageIntent | None 
    organization:str | None #organization that sent the email

    #summary of the thread/message 
    message_summary:str
    thread_summary:str | None 

    #user action needed 
    actionable:bool 
    confirmation:bool

    #agent action needed 
    requested_actions:list[str]
    follow_up:bool | None 
    follow_up_defined:str | None

"""Functions to create/run the context agent"""
#creates the context agent 
def create_context_agent(
        SKILL_FILE_PATH:pathlib.Path,
        MODEL_NAME:str,
        AGENT_NAME:str='Context Agent'
):
    #reading skill from file 
    try:
        skill_content = read_agent_skill(
            SKILL_FILE=SKILL_FILE_PATH
        )
    except FileNotFoundError as error:
        raise error
    except ValueError as error:
        raise error 

    #initalizing context agent
    context_agent = Agent(
        name=AGENT_NAME,
        model=MODEL_NAME,
        instructions=skill_content,
        output_type=ConversationContext
    )
    return context_agent 
    
#runs context agent -> async
def run_context_agent(
    agent:Agent,
    agent_prompt:str 
) -> ConversationContext:
    async def agent_run(
            agent:Agent,
            agent_prompt:str
    ) -> ConversationContext:
        try:
            result = await Runner.run(
                starting_agent=agent,
                input=agent_prompt
            )

            #getting format output 
            context_output:ConversationContext = result.final_output
            return context_output
        except Exception as error:
            raise error

    #running inner function on async thread 
    agent_output = asyncio.run(
        main=agent_run(
            agent=agent, 
            agent_prompt=agent_prompt
        )
    )
    return agent_output