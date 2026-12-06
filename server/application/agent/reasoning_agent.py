#File for the configuration of reasoning agent 
from google.genai import Client
from dataclasses import dataclass
from server.application.agent.context_agent import (
    MessageIntent,
    ConversationContext
)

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
                 AGENT_TOOLS_MAP:dict):
        #intializing sdk client -> api key
        try:
            self.agent = Client(
                api_key=GOOGLE_GEMINI_API_KEY
            )
        except Exception as error:
            raise error

        #configuring the agents attributes
        self.agent_name = MODEL_NAME
        self.tool_map = AGENT_TOOLS_MAP

    #method to run the reasoning agent 
    async def run_agent(self, 
                  skills_dict:dict,
                  agent_message:AgentMessage):
        #retrieving the agents skill 

        """Inner function -> runs reasoning loop"""
        def reasoning_loop(self,
                           skill_content:str,
                           message:AgentMessage):
            pass

        #moving 