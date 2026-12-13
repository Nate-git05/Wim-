#File for the document schema for the thread message 
from beanie import Document, Indexed
from uuid import UUID, uuid4
from pydantic import Field
from datetime import datetime

"""Document defines -> thread message for the email thread"""
class ThreadMessage(Document):
    #unique identifier
    id:UUID = Field(default_factory=uuid4) #generates the uuid ID
    conversation_thread_id:UUID

    #attribute of the message 
    subject:str | None=None
    incoming_message:str 
    replying_message:str

    #contact attributes 
    message_to:str | None 
    message_from:str | None

    #audit attributes 
    created_at:datetime

    #defining the collection for the mdoel 
    class Settings:
        name:str = 'thread_messages' #name for collection
