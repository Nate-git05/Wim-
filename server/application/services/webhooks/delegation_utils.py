#File for retrieving the delegation assigned to a webhook conversation
from server.models.relational.conversations.conversation_thread import ConversationThread
from server.models.relational.delegations.tickets import Ticket, TicketState
from server.models.relational.delegations.objectives import Objective, ObjectiveState
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

"""Helper -> loads the active ticket or objective for the thread's owner"""
async def retrieve_active_delegation(session_db:AsyncSession,
                                     conversation_thread:ConversationThread,
                                     *,
                                     allow_ticket:bool) -> Ticket | Objective | None:
    if conversation_thread.objective_id:
        query = select(Objective).where(
            Objective.id == conversation_thread.objective_id,
            Objective.user_id == conversation_thread.user_id,
            Objective.status == ObjectiveState.ACTIVE.value
        )
    elif allow_ticket and conversation_thread.ticket_id:
        query = select(Ticket).where(
            Ticket.id == conversation_thread.ticket_id,
            Ticket.user_id == conversation_thread.user_id,
            Ticket.status == TicketState.ACTIVE.value
        )
    else:
        return None

    delegation_query = await session_db.execute(query)
    return delegation_query.scalar_one_or_none()
