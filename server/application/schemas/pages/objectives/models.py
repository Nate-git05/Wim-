#File for the schemas for the objectives page
from pydantic import BaseModel

"""Schemas for the objectives page"""
#Schema for an ongoing objective
class OngoingObjectives(BaseModel):
    name:str
    objective:str
    created_at:str
    current_progress:str | None=None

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
