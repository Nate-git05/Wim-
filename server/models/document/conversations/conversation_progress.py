#File for the document schema for progress on a conversation
from beanie import Document
from pydantic import Field
from pymongo import ASCENDING, DESCENDING, IndexModel
from uuid import UUID, uuid4
from datetime import datetime, timezone
from typing import Self

"""Document defines -> a progress update for a conversation"""
class ConversationProgress(Document):
    #unique identifier
    id:UUID = Field(default_factory=uuid4)

    #relationship identifiers
    conversation_thread_id:UUID

    #progress attributes
    name:str = 'Progress update'
    progress:str

    #audit attributes
    created_at:datetime = Field(default_factory=lambda:datetime.now(timezone.utc))

    #retrieving the latest progress for the conversation
    @classmethod
    async def retrieve_latest(cls, conversation_thread_id:UUID) -> Self | None:
        return await cls.find(
            cls.conversation_thread_id == conversation_thread_id
        ).sort('-created_at').first_or_none()

    #defining the collection and index for newest-first conversation queries
    class Settings:
        name:str = 'conversation_progress'
        indexes = [
            IndexModel([('conversation_thread_id', ASCENDING), ('created_at', DESCENDING)])
        ]
