#File for the schemas for the tickets page
from pydantic import BaseModel, field_validator
from typing import Literal

"""Schemas for the tickets page"""
#Schema for a cached ticket preview
class CachedTicket(BaseModel):
    id:str #cache key for the ticket information
    name:str
    sender:str #sender's email address
    description:str

#Schema -> returns the pending ticket count and list
class TicketsPageInfo(BaseModel):
    num_cached_tickets:int
    cached_tickets:list[CachedTicket] | str
    precursor:str | None=None
    cursor:str | None=None

#Schema for a sender or recipient shown on the ticket details page
class TicketContact(BaseModel):
    address:str
    name:str | None=None #name from the graph when the contact is validated

#Schema -> returns the details for a specific pending ticket
class TicketDetails(BaseModel):
    name:str
    organization:str | None=None
    state:Literal['ACTIVE']='ACTIVE'
    sender:TicketContact
    recipients:list[TicketContact]
    summary:str
    requested_actions:list[str]
    email_key:str

#Schema -> returns the original email behind a pending ticket
class TicketEmail(BaseModel):
    subject:str | None
    text:str | None
    sent_at:str | None
    sender:TicketContact
    recipients:list[TicketContact]

#Schema -> confirms that a pending ticket was declined
class CancelTicketResponse(BaseModel):
    response:str

#Schema -> accepts the user's instructions for delegating a pending ticket
class DelegateTicketRequest(BaseModel):
    instructions:str
    check_ins:list[str] = []

    @field_validator('instructions')
    @classmethod
    def validate_instructions(cls, value:str) -> str:
        instructions = value.strip()
        if not instructions:
            raise ValueError('Ticket instructions cannot be blank.')
        return instructions

#Schema -> identifies the saved ticket and reports the delegation outcome
class DelegateTicketResponse(BaseModel):
    ticket_id:str
    response:str
