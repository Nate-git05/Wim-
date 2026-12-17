#File for the Profile page response schemas
from typing import Annotated, Literal
from uuid import UUID
from pydantic import BaseModel, EmailStr, HttpUrl, StringConstraints


class UserInfo(BaseModel):
    full_name:str #first and last name joined with a space
    username:str
    member_since:str
    email:EmailStr | None=None

class AgentInfo(BaseModel):
    agent_address:EmailStr | None
    state:Literal['Active and reachable', 'Inactive']

class ProfilePageInfo(BaseModel):
    user_info:UserInfo
    agent_info:AgentInfo
    connected_emails:list[EmailStr] | None

    num_connected_emails:int | None


class ConnectMailbox(BaseModel):
    email:EmailStr
    connect_calendar:bool=False
    return_to_profile:bool=False


class MailboxAuthorization(BaseModel):
    url:HttpUrl


class PendingMailbox(ConnectMailbox):
    user_id:UUID
    account_id:UUID
    provider:str


class ConnectedMailbox(BaseModel):
    email:EmailStr
    account_id:UUID
    state:Literal['init', 'connecting', 'syncing', 'connected']


class MailboxPolicyPrompts(BaseModel):
    accepting_prompt:Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    responding_prompt:Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ChannelPolicy(BaseModel):
    name:str
    description:str


class ProfileChannel(BaseModel):
    id:UUID
    address:EmailStr
    provider:Literal['agentmail', 'email_engine']
    accepting_policy:ChannelPolicy | None=None
    responding_policy:ChannelPolicy | None=None
