#File for the schema model for the home page 
from pydantic import BaseModel

"""Schemas for the home page"""
#Schema for the latest delegation
class LatestDelegation(BaseModel):
    summary:str
    question:str
    sent_at:str

#Schema for the latest activities 
class LatestActivity(BaseModel):
    activity_name:str
    activity_description:str
    activity_type:str
    created_at:str | None=None

#Schema -> returns home page info
class HomePageInfo(BaseModel):
    current_date:str 
    user_first_name:str
    agent_mail_id:str
    agent_mail_state:str
    num_of_connected_accounts:int
    num_of_pending_tickets:int
    num_of_active_jobs:int 
    latest_delegation:LatestDelegation | str
    latest_activitess:list[LatestActivity] | None
