from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class InboxEntry(BaseModel):
    id:UUID
    name:str
    description:str
    type:str
    status:Literal['pending', 'resolved']
    created_at:datetime
    unread:bool = False
    question:str | None = None
    conversation_thread_id:UUID | None = None
    decision:str | None = None
    response:str | None = None
    can_respond:bool = False


class InboxPage(BaseModel):
    items:list[InboxEntry]
    pending_count:int
    confirmation_count:int
    next_offset:int | None


class InboxResponseRequest(BaseModel):
    decision:Literal['approve', 'decline', 'instructions']
    instructions:str = Field(default='', max_length=6000)

    @model_validator(mode='after')
    def check_instructions(self):
        self.instructions = self.instructions.strip()
        if self.decision == 'instructions' and not self.instructions:
            raise ValueError('Enter instructions for Wim.')
        return self


class InboxActionResponse(BaseModel):
    response:str
