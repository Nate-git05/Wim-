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
import json
from enum import StrEnum
from server.application.services.webhooks.event_log import log_mail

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
    objective_payload:dict | None=None
    ticket_email:dict | None=None
    owner_approval:dict[str, str] | None=None

"""Configuration for the Reasoning Agent"""
class ReasoningAgent:
    def __init__(self,
                 GOOGLE_GEMINI_API_KEY:str,
                 MODEL_NAME:str,
                 AGENT_TOOLS_SCHEMAS:list[dict],
                 AGENT_TOOLS_MAP:dict,
                 REASONING_SKILLS:dict[str, str]):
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

        self.skills_dict = REASONING_SKILLS

    #method -> retrieves the instruction for a message type or tool guide
    def retrieve_agent_instruction(self, skill_name:str) -> str:
        skill = self.skills_dict.get(skill_name)
        if not skill:
            raise ValueError(f'No reasoning agent skill is configured for {skill_name!r}.')

        return skill

    #method -> returns the system instructions and user input for Gemini
    @staticmethod
    def configure_agent_payload(message_type:MessageType,
                                system_instruction:str,
                                delegation:str | None,
                                policy:str,
                                message:str, #message -> Ticket/Objective/Context
                                check_ins:list[str] | None):
        if message_type == MessageType.CONTEXT:
            user_content = [
                {'type':'responding_instruction', 'content':policy},
                {'type':'delegation', 'content':delegation},
                {'type':'context', 'content':message}
            ]
        elif message_type == MessageType.TICKET:
            user_content = [
                {'type':'responding_instructions', 'content':policy},
                {'type':'ticket_objective', 'content':message},
                {'type':'check_ins', 'content':check_ins}
            ]
        else:
            user_content = [
                {'type':'responding_instructions', 'content':policy},
                {'type':'objective', 'content':message}
            ]

        return {
            'system_instruction':system_instruction,
            'input':user_content
        }

    #method to run the reasoning agent
    async def run_agent(self,
                        delegation:str | None, #delegation for the ticket
                        agent_message:AgentMessage, *,
                        tool_arguments:dict[str, dict] | None=None,
                        objective_payload_key:str | None=None):
        #retrieving the instruction for the delegated task and the email tool guide
        task_instruction = self.retrieve_agent_instruction(agent_message.message_type.value)
        email_tools_skill = self.retrieve_agent_instruction('email_tools')
        system_instruction = f'{task_instruction}\n\n{email_tools_skill}'

        #messages for the reasoning agent 
        if agent_message.message_type == MessageType.CONTEXT:
            reasoning_agent_str = json.dumps(
                {
                    'thread_summary':agent_message.context_message.thread_summary,
                    'message_summary':agent_message.context_message.message_summary,
                    'confirmation':agent_message.context_message.confirmation,
                    'actionable':agent_message.context_message.actionable,
                    'requested_actions':agent_message.context_message.requested_actions,
                    'owner_approval':agent_message.owner_approval,
                    'contacts':{
                        'user':agent_message.context_message.user_channel,
                        'other':agent_message.context_message.other_channel
                    }
                }
            )
        elif agent_message.message_type == MessageType.TICKET:
            reasoning_agent_str = json.dumps(
                {
                    'name':agent_message.ticket_object.name,
                    'description':agent_message.ticket_object.description,
                    'objective':agent_message.ticket_object.objective,
                    'instructions':agent_message.ticket_object.instructions,
                    'original_email':agent_message.ticket_email,
                    'users':{
                        'user':agent_message.ticket_object.user,
                        'other':agent_message.ticket_object.user_contact
                    }
                }
            )
        elif agent_message.message_type == MessageType.OBJECTIVE:
            if agent_message.objective_payload is None:
                raise ValueError('An objective payload is required for an objective message.')
            reasoning_agent_str = json.dumps(agent_message.objective_payload)

        #payload for the agent 
        message_payload = self.configure_agent_payload(
            message_type=agent_message.message_type,
            system_instruction=system_instruction,
            delegation=delegation if delegation else None,
            policy=agent_message.policy_instructions,
            message=reasoning_agent_str,
            check_ins=agent_message.ticket_object.check_ins if agent_message.message_type == MessageType.TICKET else None
        )

        #providing server-side arguments after the model chooses a tool
        tool_arguments = dict(tool_arguments or {})
        if agent_message.message_type == MessageType.OBJECTIVE and objective_payload_key:
            tool_arguments['initiate_email'] = {'payload_key':objective_payload_key}
            tool_arguments['initiate_agentmail_email'] = {'payload_key':objective_payload_key}

        calendar_tools = {'check_calendar_availability', 'book_calendar_event'}
        tool_schemas = {
            schema['name']:schema for schema in self.tool_schemas
            if schema['name'] not in calendar_tools or schema['name'] in tool_arguments
        }

        #running the Gemini requests off the event loop and awaiting the async workers
        log_mail('reasoning.started', message_type=agent_message.message_type, available_tools=list(tool_arguments))
        response = await asyncio.to_thread(
            self.agent.interactions.create,
            model=self.agent_name,
            system_instruction=message_payload['system_instruction'],
            input=json.dumps(message_payload['input']),
            tools=list(tool_schemas.values())
        )
        while True:
            agent_tool_calls = [step for step in response.steps if step.type == 'function_call']
            if not agent_tool_calls:
                log_mail('reasoning.finished', message_type=agent_message.message_type, outcome='no_more_tool_calls')
                return

            results = []
            for tool_called in agent_tool_calls:
                name = tool_called.name
                tool = self.tool_map.get(name)
                schema = tool_schemas.get(name)
                log_mail('reasoning.tool', tool=name if schema else 'unknown', available=name in tool_arguments)
                if not tool or not schema or name not in tool_arguments:
                    output = 'This tool is unavailable for the current conversation.'
                else:
                    try:
                        #using only the schema fields supplied by the model
                        args = tool_called.arguments
                        if isinstance(args, str):
                            args = json.loads(args)
                        parameters = schema['parameters']
                        if not isinstance(args, dict) or not all(
                            isinstance(args.get(key), str) for key in parameters['required']
                        ):
                            output = 'The tool call is missing required text arguments.'
                        else:
                            model_args = {key:args[key] for key in parameters['properties'] if key in args}
                            output = await tool(**model_args, **tool_arguments[name])
                    except Exception:
                        output = 'The tool encountered an unexpected error. Check the action status before retrying.'

                results.append({
                    'type':'function_result',
                    'name':name,
                    'call_id':tool_called.id,
                    'result':[{'type':'text', 'text':output}]
                })

            response = await asyncio.to_thread(
                self.agent.interactions.create,
                model=self.agent_name,
                previous_interaction_id=response.id,
                tools=list(tool_schemas.values()),
                input=results
            )
