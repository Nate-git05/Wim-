#File for the configuration of reasoning agent 
import asyncio
from google.genai import Client
from dataclasses import dataclass
from server.application.agent.triage_agent import (
    ConversationContext
)
from server.models.relational.delegations.tickets import (
    Ticket
)
from server.models.relational.delegations.objectives import (
    Objective
)
import json
from enum import StrEnum

"""Model/Enum for the reasoning agent message"""
#Enum for the agent 
class MessageType(StrEnum):
    OBJECTIVE='objective'
    TICKET='ticket'
    CONTEXT='context'

#Model for the agent message 
@dataclass
class AgentMessage:
    message_type:MessageType
    policy_instructions:str #how agent responds 

    #different messages for the agent 
    context_message:ConversationContext | None 
    ticket_object:Ticket | None
    objective_object:Objective | None

"""Configuration for the Reasoning Agent"""
class ReasoningAgent:
    def __init__(self,
                 GOOGLE_GEMINI_API_KEY:str,
                 MODEL_NAME:str,
                 AGENT_TOOLS_SCHEMAS:list[dict],
                 AGENT_TOOLS_MAP:dict):
        #intializing sdk client -> api key
        try:
            self.agent = Client(
                api_key=GOOGLE_GEMINI_API_KEY
            )
        except ValueError as error:
            raise error

        #configuring the agents attributes
        self.agent_name = MODEL_NAME
        self.tool_schemas = AGENT_TOOLS_SCHEMAS #list -> tool defined schemas 
        self.tool_map = AGENT_TOOLS_MAP #dict: maps function name -> function wrapper 

    #method -> returns agent payload 
    @staticmethod
    def configure_agent_payload(message_type:MessageType,
                                skill:str | None, 
                                delegation:str | None,
                                policy:str, 
                                message:str, #message -> Ticket/Objective/Context
                                check_ins:list[str] | None): 
        if message_type == MessageType.CONTEXT:
            return [
                {
                    #system prompt -> llm instructions 
                    'role':'system',
                    'content':skill
                },
                {
                    #user message 
                    'role':'user',
                    'content':[
                        {
                            'type':'responding_instruction',
                            'content':policy
                        },
                        {
                            'type':'delegation',
                            'content':delegation
                        },
                        {
                            'type':'context',
                            'content':message
                        }
                    ]
                }
            ]
        elif message_type == MessageType.TICKET:
            return [
                {
                    'role':'system',
                    'content':skill
                },
                {
                    'role':'user',
                    'content':[
                        {
                            'type':'responding_instructions',
                            'content':policy 
                        },
                        {
                            'type':'ticket_objective',
                            'content':message 
                        },
                        {
                            'type':'check_ins',
                            'content':check_ins
                        }
                    ]
                }
            ]
        elif message_type == MessageType.OBJECTIVE:
            return [
                {
                    'role':'user',
                    'content':[
                        {
                            'type':'responding_instructions',
                            'content':policy
                        },
                        {
                            'type':'objective',
                            'content':message
                        }
                    ]
                }
            ]
    
    #method to run the reasoning agent 
    async def run_agent(self, 
                        message_type:MessageType,
                        skills_dict:dict | None,
                        delegation:str | None, #delegation for the ticket
                        agent_message:AgentMessage | None):
        #retrieving the agents skill -> if context message 
        if agent_message.context_message or agent_message.ticket_object:
            agent_skill = skills_dict.get(
                key=agent_message.context_message.message_intent
            )
            if not agent_skill:
                raise ValueError(f'No reasoning agent skill is configured for message intent {agent_message.context_message.message_intent!r}.')

        #messages for the reasoning agent 
        if message_type == MessageType.CONTEXT:
            reasoning_agent_str = json.dumps(
                {
                    'thread_summary':agent_message.context_message.thread_summary,
                    'message_summary':agent_message.context_message.message_summary,
                    'requested_actions':agent_message.context_message.requested_actions,
                    'contacts':{
                        'user':agent_message.context_message.user_channel,
                        'other':agent_message.context_message.other_channel
                    }
                }
            )
        elif message_type == MessageType.TICKET:
            reasoning_agent_str = json.dumps(
                {
                    'objective':agent_message.ticket_object.objective,
                    'instruction':agent_message.ticket_object.instructions,
                    'users':{
                        'user':agent_message.ticket_object.user,
                        'other':agent_message.ticket_object.user_contact
                    }
                }
            )
        elif message_type == MessageType.OBJECTIVE:
            reasoning_agent_str = json.dumps(
                {
                    'name':agent_message.objective_object.name,
                    'objective':agent_message.objective_object.objective,
                    'instructions':agent_message.objective_object.instructions,
                    'users':{
                        'user':agent_message.objective_object.user,
                        'contacted_user':agent_message.objective_object.contact_user
                    }
                }
            )

        #payload for the agent 
        message_payload = self.configure_agent_payload(
            message_type=message_type,
            skill=agent_skill if (message_type == MessageType.CONTEXT) or (message_type == MessageType.TICKET) else None,
            delegation=delegation if delegation else None,
            policy=agent_message.policy_instructions,
            message=reasoning_agent_str,
            check_ins=agent_message.ticket_object.check_ins if message_type == MessageType.TICKET else None
        )

        """Inner function -> runs reasoning loop"""
        def reasoning_loop(message:str,
                           self=self, #reference default value -> object 
                           GENERATION_CONFIG:dict={'tool_choice':'any'}): 
            try:
                #initial agent interaction 
                response = self.agent.interactions.create(
                    model=self.agent_name,
                    input=message,
                    tools=self.tool_schemas,
                    generation_config=GENERATION_CONFIG #ensures agent calls atleast one tool 
                )

                """
                Agent Execution Loop:
                - Run continuous reasoning step.
                - Extract requested tool calls.
                - Execute each tool with provided arguments and append outputs.
                """
                while True:
                    #steps that hold tools agent called 
                    agent_tool_calls = [tool for tool in response.steps if tool.type == 'function_call']

                    #check if agent made tool call
                    if not agent_tool_calls:
                        break 

                    results = [] #list to hold result of tool called 
                    for tool_called in agent_tool_calls:
                        #getting function attributes 
                        name = tool_called.name
                        args = json.loads(tool_called.arguments) #loads params -> python dict 

                        tool = self.tool_map.get(name) #getting tool that was called 
                        if not tool:
                            raise Exception('Unable to locate tool called by agent.')

                        output = tool(**args) #running tool -> unpacks kwargs into tool
                        output_str = json.dumps(output)

                        #getting result of tool call 
                        tool_result = {
                            'type':'function_result',
                            'name':f'{name}',
                            'call_id':tool_called.id,
                            'result':{
                                'type':'text',
                                'text':output_str
                            }
                        }
                        results.append(tool_result) #appending result to list 

                    #getting agent response again 
                    response = self.agent.interactions.create(
                        model=self.agent,
                        previous_interaction_id=response.id, #id for the prev response 
                        tools=self.tool_schemas,
                        input=results
                    )
            except Exception as error:
                raise error 

            return 
        
        #pushes run_agent to separate thread; inner function keeps app's resource access
        try:
            await asyncio.to_thread(reasoning_loop, self=self, 
                                    skill_content=agent_skill,
                                    message=message_payload)
        except ValueError as error:
            raise error 

        return #returns from outer loop