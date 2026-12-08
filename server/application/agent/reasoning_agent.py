#File for the configuration of reasoning agent 
import asyncio
from google.genai import Client
from dataclasses import dataclass
from server.application.agent.triage.context_agent import (
    MessageIntent,
    ConversationContext
)
import json

"""Model for the reasoning agent message"""
@dataclass
class AgentMessage:
    message_intent:MessageIntent
    context_message:ConversationContext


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

    #method configures agent message payload 
    @staticmethod
    def configure_agent_payload(skill:str, message:str):
        #returns list containing agent message 
        return [
            {
            'message':[
                {
                    'role':'system',
                    'content':skill
                },
                {
                    'role':'user',
                    'content':message
                }
            ]
        }
    ]

    #method to run the reasoning agent 
    async def run_agent(self, 
                  skills_dict:dict,
                  agent_message:AgentMessage):
        #retrieving the agents skill -> message intent 
        agent_skill = skills_dict.get(
            key=agent_message.message_intent
        )

        #defining the message payload for the agent 
        context_message_str = agent_message.context_message.model_dump_json() #python schema -> str
        message_payload = self.configure_agent_payload(
            skill=agent_skill,
            message=context_message_str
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
                        args = tool_called.arguments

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