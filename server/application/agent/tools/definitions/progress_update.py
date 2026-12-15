#File for the worker that saves conversation progress
from server.models.document.conversations.conversation_progress import ConversationProgress
from uuid import UUID

"""Worker -> records what changed in a conversation"""
async def save_conversation_progress(conversation_thread_id:UUID,
                                     progress_summary:str,
                                     progress_name:str | None=None):
    progress = ConversationProgress(
        conversation_thread_id=conversation_thread_id,
        progress=progress_summary.strip()
    )
    if isinstance(progress_name, str) and progress_name.strip():
        progress.name = progress_name.strip()

    await progress.insert()
