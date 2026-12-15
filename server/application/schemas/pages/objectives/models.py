#File for the schemas for the objectives page
from pydantic import BaseModel

"""Schemas for the objectives page"""
#Schema for an ongoing objective
class OngoingObjectives(BaseModel):
    id:str
    name:str
    objective:str
    created_at:str
    current_progress:str | None=None
    last_progress_time:str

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

#Schema -> returns the details for a specific objective
class ObjectivePageInfo(BaseModel):
    name:str
    objective:str
    instructions:str
    communication_channel:str #email address the agent uses for the objective
    conversation_channel:list[str] #email addresses of the people the agent is communicating with
    progress:list[ObjectiveProgress]
