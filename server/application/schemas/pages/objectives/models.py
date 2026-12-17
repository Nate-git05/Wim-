#File for the schemas for the objectives page
from pydantic import BaseModel, EmailStr, RootModel, field_validator
from uuid import UUID

"""Schemas for the objectives page"""
#Schema for an ongoing objective
class OngoingObjectives(BaseModel):
    id:str
    name:str
    objective:str
    created_at:str
    current_progress:str | None=None
    last_progress_time:str
    status:str='ACTIVE'
    contact:str | None=None

#Schema for the user's active and completed objective counts
class UserObjectives(BaseModel):
    active:int
    completed:int

#Schema -> returns the objective list and totals for the page
class ObjectivesPageInfo(BaseModel):
    ongoing_objectives:list[OngoingObjectives] | str
    user_objectives:UserObjectives
    precursor:str | None #ISO datetime of the first objective in the returned list
    cursor:str | None #ISO datetime of the last objective in the returned list

#Schema for a progress update on an objective
class ObjectiveProgress(BaseModel):
    name:str
    progress:str
    created_at:str | None=None

#Schema -> returns the details for a specific objective
class ObjectivePageInfo(BaseModel):
    name:str
    objective:str
    instructions:str
    communication_channel:str #email address the agent uses for the objective
    conversation_channel:list[str] #email addresses of the people the agent is communicating with
    progress:list[ObjectiveProgress]
    status:str='ACTIVE'
    assigned_at:str | None=None
    required_confirmations:list[str]=[]
    conversation_thread_id:UUID | None=None

#Schema -> returns the result of canceling or handing back an objective
class ObjectiveActionResponse(RootModel[str]):
    pass

#Schema -> accepts the user's inputs for creating an objective
class CreateObjectiveRequest(BaseModel):
    name:str
    objective:str
    instructions:str
    contacts_emails_to:list[EmailStr]
    communication_channel:EmailStr
    required_confirmations:list[str] = []

    @field_validator('name', 'objective', 'instructions')
    @classmethod
    def validate_required_text(cls, value:str) -> str:
        if not value.strip():
            raise ValueError('This field cannot be blank.')
        return value

    @field_validator('contacts_emails_to')
    @classmethod
    def validate_recipients(cls, value:list[str]) -> list[str]:
        if not value:
            raise ValueError('At least one recipient is required.')
        return value
