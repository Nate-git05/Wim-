#File for the context agent
from agents import Agent
from agents.run import Runner
from pydantic import (
    BaseModel,
    EmailStr
)
from enum import StrEnum
from pathlib import Path
from dataclasses import dataclass
import json

"""Models/Enums for the context agent"""
#Enum for the intent of the message
class MessageIntent(StrEnum):
    SCHEDULING = "scheduling"
    NEGOTIATION = "negotiation"
    CANCELLATION = "cancellation"
    INQUIRY = "inquiry"
    INFORMATIONAL = "informational"
    UNKNOWN = "unknown"

#Model for the input to the agent
class ContextInput(BaseModel):
    policy_instructions:str #instructions for if agent accepts/declines 
    previous_thread:str | None 
    current_email:str
    thread_id:str | None=None

    agent_channel:bool #whether it comes from agent owned channel 

#Model for context for thread/message sent to agent
class ConversationContext(BaseModel):
    #attributes of the model 
    response_needed:bool #determines whether the email worth responding to 
    message_intent:MessageIntent | None 
    organization:str | None #organization that sent the email

    #summary of the thread/message 
    message_summary:str
    thread_summary:str | None 
    thread_id:str | None=None #provider thread ID for the reply worker

    #user action needed 
    actionable:bool 
    confirmation:bool

    #agent action needed 
    requested_actions:list[str]
    follow_up:bool | None 
    follow_up_defined:str | None

    #contact attributes 
    user_channel:str 
    other_channel:str

#Model for a pending ticket 
class PendingTicket(BaseModel):
    name:str
    organization:str
    summary:str #summary of the email passed 

#Model for the Context agent output
class ContextAgentOutput(BaseModel):
    conversation_context:ConversationContext | None
    pending_ticket:PendingTicket | None

"""Models for the policy agent"""
#Mdefined message for policy agent 
@dataclass
class PolicyAgentMessage:
    accepting_preferences:str
    responding_preference:str

#defined policy for the agent
class DefinedPolicy(BaseModel):
    name:str
    decription:str
    instructions:str

#Formatted output for the 
class PolicyProposal(BaseModel):
    accepting_policy:DefinedPolicy
    responding_policy:DefinedPolicy

"""Models for the ticket agent"""
#formated output -> pydantic model 
class DefinedTicket(BaseModel):
    name:str
    description:str
    objective:str
    instructions:str

"""
Defining the class for the triage agent -> 
-Policy Agent 
-Ticket Agent 
-Content Agent
"""
#Enum for the triage agents
class AgentType(StrEnum):
    CONTEXT='context'
    POLICY='policy'
    TICKET='ticket' #user configures ticket -> SQL object 
    TICKET_OBJECTIVE='ticket_objective' #defines incoming for ticket page 

"""Functions to create/run the context agent"""
class TriageAgent:
    def __init__(self,
                 MODEL_NAME:str):
        #GPT-6 Luna models
        self.model_name = MODEL_NAME

    #method to retrieve agent skill
    @staticmethod 
    def retrieve_agent_instruction(agent_type:AgentType,
                                   skills_dict:dict[str, Path]):
        skill_content = skills_dict.get(agent_type.value)
        if not skill_content:
            raise ValueError(f'No skill is configured for the {agent_type.value} agent.')

        return skill_content #returns the agents skill

    #static method -> returns policy agent message 
    @staticmethod
    def policy_agent_message(message:PolicyAgentMessage):
        return {
            'message':[
                {
                    'type':'accepting_preferences',
                    'content':message.accepting_preferences
                },
                {
                    'type':'responding_preferences',
                    'content':message.responding_preference
                }
            ]
        }

    #static method to define context agent message 
    @staticmethod
    def context_agent_message(message:ContextInput):
        return [
            {
                'type':'accepting_policy',
                'instructions':message.policy_instructions
            },
            {
                'type':'email_context',
                'content':{
                    'previous_thread':message.previous_thread,
                    'current_email':message.current_email,
                    'thread_id':message.thread_id
                }
            }
        ]

    #static method -> creates ticket agent message 
    @staticmethod 
    def ticket_agent_message(agent_type:AgentType, message:str, cached_ticket:str | None):
        #message for the cached ticket and user instruction 
        return [
            {
                'type':'pending_ticket', #ticket sitting in cache
                'content':cached_ticket
            },
            {
                'type':'user_instruction',
                'content':message #NL by the user for the ticket
            }
        ]

    #method -> creates/runs context agent 
    async def create_run_context_agent(self, 
                                       message:ContextInput,
                                       agent_type:AgentType,
                                       skills_dict:dict[str, Path],
                                       AGENT_NAME:str='Context Agent') -> ContextAgentOutput:
        agent_skill = self.retrieve_agent_instruction(
            agent_type=agent_type,
            skills_dict=skills_dict
        )

        #creating the agent 
        context_agent = Agent(
            name=AGENT_NAME,
            model=self.model_name,
            instructions=agent_skill,
            output_type=ContextAgentOutput
        )

        #message for the agent 
        agent_message = json.dumps(self.context_agent_message(message))

        result = await Runner.run(
            starting_agent=context_agent,
            input=agent_message
        )
        context_output = result.final_output
        if context_output.conversation_context is not None:
            #retaining the thread ID provided by the server
            context_output.conversation_context.thread_id = message.thread_id

        return context_output

    #method -> creates/runs policy agent 
    async def create_run_policy_agent(self,
                                      policy_message:PolicyProposal,
                                      agent_type:AgentType,
                                      skills_dict:dict[str, Path],
                                      AGENT_NAME:str='Policy Agent'):
        agent_skill = self.retrieve_agent_instruction(
            agent_type=agent_type,
            skills_dict=skills_dict
        )

        #initializing policy agent 
        policy_agent = Agent(
            name=AGENT_NAME,
            model=self.model_name,
            instructions=agent_skill,
            output_type=PolicyProposal
        )

        #message for the policy agent
        message_payload = json.dumps(self.policy_agent_message(policy_message))

        result = await Runner.run(
            starting_agent=policy_agent,
            input=message_payload
        )
        return result.final_output

    #method -> creates/runs ticket agent 
    async def create_run_ticket_agent(self, 
                                      agent_type:AgentType,
                                      skills_dict:dict,
                                      cached_ticket:str,
                                      user_message:str,
                                      AGENT_NAME:str='Ticket Agent'):
        #retrieving agents skill
        agent_skill = self.retrieve_agent_instruction(
            agent_type=agent_type,
            skills_dict=skills_dict
        )

        #configuring the agent
        ticket_agent = Agent(
            name=AGENT_NAME,
            model=self.model_name,
            instructions=agent_skill,
            output_type=DefinedTicket 
        )

        #creating message for the ticket agent 
        agent_message = self.ticket_agent_message(
            agent_type=agent_type, 
            message=user_message,
            cached_ticket=cached_ticket
        )
        message_str = json.dumps(agent_message) 

        result = await Runner.run(
            starting_agent=ticket_agent,
            input=message_str
        )
        return result.final_output
