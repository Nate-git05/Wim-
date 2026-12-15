#File for the Profile page response schemas
from typing import Literal
from pydantic import BaseModel, EmailStr


class UserInfo(BaseModel):
    full_name:str #first and last name joined with a space
    username:str
    member_since:str

class AgentInfo(BaseModel):
    agent_address:EmailStr | None
    state:Literal['Active and reachable', 'Inactive']

class ProfilePageInfo(BaseModel):
    user_info:UserInfo
    agent_info:AgentInfo
    connected_emails:list[EmailStr] | None

    num_connected_emails:int | None
