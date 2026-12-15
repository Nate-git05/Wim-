#Models used by both Wim startup and the MongoDB schema migration
from beanie import init_beanie
from pymongo.asynchronous.database import AsyncDatabase

from server.models.document.conversations.conversation_progress import ConversationProgress
from server.models.document.conversations.conversation_thread import ThreadMessage
from server.models.document.intervene.intervene import Intervene

DOCUMENT_MODELS = (ThreadMessage, ConversationProgress, Intervene)


async def initialize_document_models(database:AsyncDatabase):
    await init_beanie(database=database, document_models=DOCUMENT_MODELS, allow_index_dropping=False)
