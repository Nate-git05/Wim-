from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class NetworkEntry(BaseModel):
    id:str
    name:str
    description:str | None = None
    address:str | None = None
    domain:str | None = None
    participant_count:int = 0
    thread_count:int = 0
    contact_count:int = 0


class NetworkPage(BaseModel):
    items:list[NetworkEntry]
    counts:dict[str, int]
    total:int
    next_offset:int | None


class NetworkDetail(NetworkEntry):
    contacts:list[NetworkEntry] = Field(default_factory=list)
    conversations:list[NetworkEntry] = Field(default_factory=list)
    thread_ids:list[UUID] = Field(default_factory=list)


class ThreadExchange(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id:UUID
    subject:str | None
    incoming_message:str
    replying_message:str
    message_from:str | None
    message_to:str | None
    created_at:datetime


class NetworkThread(BaseModel):
    id:UUID
    exchanges:list[ThreadExchange]
    next_offset:int | None
