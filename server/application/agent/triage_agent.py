#File for the context agent
from agents import Agent
from agents.run import Runner
from pydantic import BaseModel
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
    policy_instructions:str
    previous_thread:str
    current_email:str

#Model for context for thread/message sent to agent
class ConversationContext(BaseModel):
    #attributes of the model 
    response_needed:bool #determines whether the email worth responding to 
    message_intent:MessageIntent | None 
    organization:str | None #organization that sent the email

    #summary of the thread/message 
    message_summary:str
    thread_summary:str | None 

    #user action needed 
    actionable:bool | None
    confirmation:bool

    #agent action needed 
    requested_actions:list[str]
    follow_up:bool | None 
    follow_up_defined:str | None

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
    TICKET='ticket'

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
        #match-case for agent type 
        match agent_type:
            #context agent
            case AgentType.CONTEXT:
                skill_content = skills_dict.get(agent_type.value)
                if not skill_content:
                    raise ValueError('No skill is configured for the context agent.')

                return skill_content

            #policy agent 
            case AgentType.POLICY:
                skill_content = skills_dict.get(agent_type.value)
                if not skill_content:
                    raise ValueError('No skill is configured for the policy agent.')

                return skill_content

            #ticket agent 
            case AgentType.TICKET:
                skill_content = skills_dict.get(agent_type.value)
                if not skill_content:
                    raise ValueError('No skill is configured for the ticket agent.')

                return skill_content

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
                    'current_email':message.current_email
                }
            }
        ]

    #method -> creates/runs context agent 
    async def create_run_context_agent(self, 
                                       message:ContextInput,
                                       agent_type:AgentType,
                                       AGENT_NAME:str='Context Agent') -> ConversationContext:
        agent_skill = self.retrieve_agent_instruction(
            agent_type=agent_type
        )

        #creating the agent 
        context_agent = create_context_agent(
            SKILL_CONTENT=agent_skill,
            MODEL_NAME=self.model_name,
            AGENT_NAME=AGENT_NAME,
        )

        #message for the agent 
        agent_message = json.dumps(self.context_agent_message(message))

        """
        Inner function 
        -Runs the context agent 
        -Agent returns pydantic model 
        """
        async def run_context_agent(agent:Agent,
                                    prompt:str) -> ConversationContext:
            try:
                result = await Runner.run(
                    starting_agent=agent, 
                    input=prompt
                )

                #getting pydantic model from result 
                output:ConversationContext = result.final_output
                return output
            except Exception as error:
                raise error 

        #running inner function 
        try:
            agent_result = await run_context_agent(
                agent=context_agent,
                prompt=agent_message
            )
            return agent_result #returning result of the agent 
        except Exception as error:
            raise error

    #method -> creates/runs policy agent 
    async def create_run_policy_agent(self,
                                      policy_message:PolicyProposal,
                                      agent_type:AgentType,
                                      AGENT_NAME:str='Policy Agent'):
        agent_skill = self.retrieve_agent_instruction(
            agent_type=agent_type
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

        """
        Inner function 
        -Runs policy agent -> async 
        -Agent returns pydantic model 
        """
        async def run_policy_agent(agent:Agent,
                                   prompt:str):
            try:
                result = await Runner.run(
                    starting_agent=agent,
                    input=prompt
                )

                output:DefinedPolicy = result.final_output #formatted output 
                return output
            except Exception as error:
                raise error

        #running the policy agent 
        try:
            policy = await run_policy_agent(
                agent=policy_agent,
                prompt=message_payload
            )

            return policy
        except Exception as error:
            raise error

    #method -> creates/runs ticket agent 
    async def create_run_ticket_agent(self, 
                                      agent_type:AgentType,
                                      AGENT_NAME:str='Ticket Agent'):
        pass
