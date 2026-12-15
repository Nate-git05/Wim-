#File for the worker that saves conversation progress
from server.models.document.conversations.conversation_progress import ConversationProgress
from uuid import UUID

"""Worker -> records what changed in a conversation"""
async def save_conversation_progress(conversation_thread_id:UUID, progress_summary:str):
    progress = ConversationProgress(
        conversation_thread_id=conversation_thread_id,
        progress=progress_summary.strip()
    )
    await progress.insert()
