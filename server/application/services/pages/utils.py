#File for the helpers used by the page routes
from server.models.document.conversations.conversation_progress import ConversationProgress
from server.models.relational.conversations.conversation_thread import ConversationThread
from server.models.relational.delegations.objectives import Objective
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime

#helper -> formats the date shown on a page
def format_page_date(value:datetime) -> str:
    return f'{value:%b} {value.day}, {value:%A}'

"""Helper -> retrieves the latest progress for an objective"""
async def retrieve_objective_progress(objective:Objective,
                                      session_db:AsyncSession) -> ConversationProgress | None:
    #getting the conversation thread assigned to the objective
    thread_query = await session_db.execute(select(ConversationThread).where(
        ConversationThread.objective_id == objective.id,
        ConversationThread.user_id == objective.user_id
    ))
    conversation_thread = thread_query.scalar_one_or_none()
    if not conversation_thread:
        return None

    #getting the most recent progress update for the thread
    return await ConversationProgress.retrieve_latest(conversation_thread.id)
