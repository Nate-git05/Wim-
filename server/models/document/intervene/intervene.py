#File for the document schema for an agent intervention
from beanie import Document
from pydantic import Field
from uuid import UUID, uuid4
from datetime import datetime

"""Document defines -> a user intervention for an email conversation"""
class Intervene(Document):
    #unique identifiers
    id:UUID = Field(default_factory=uuid4)
    conversation_thread_id:UUID
    thread_id:str #provider thread ID

    #intervention attributes
    summary:str
    confirmation_question:str
    decision:str | None=None
    response:str | None=None

    #contact attributes
    message_to:str
    message_from:str

    #audit attributes
    created_at:datetime
    replied_at:datetime | None=None

    #defining the collection for the model
    class Settings:
        name:str = 'intervenes'
