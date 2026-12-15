#File for the SQL model for the defined ticket 
from server.models.relational.base import Base
from sqlalchemy import (
    text,
    Uuid,
    String,
    ForeignKey,
    DateTime
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import (
    Mapped,
    mapped_column
)
from uuid import UUID
from datetime import datetime
from enum import StrEnum

#states for a delegated ticket
class TicketState(StrEnum):
    ACTIVE='ACTIVE'
    COMPLETED='COMPLETED'

"""SQL model -> defines what the agent will do from incoming email"""
class Ticket(Base):
    __tablename__ = 'tickets'

    #unique identifier 
    id:Mapped[UUID] = mapped_column(Uuid(as_uuid=True),
                                    primary_key=True,
                                    server_default=text('gen_random_uuid()'))

    """
    Attributes for the Ticket
    -name -> Title for the ticket 
    -description -> Explains what the ticket does
    -objective -> Defines what the agent is set to accomplish
    -instructions -> Formal instructions for how the agent completes objective
    """
    name:Mapped[str] = mapped_column(String, nullable=False)
    description:Mapped[str] = mapped_column(String, nullable=False)
    objective:Mapped[str] = mapped_column(String, nullable=False)
    instructions:Mapped[str] = mapped_column(String, nullable=False)

    #completion attributes
    status:Mapped[str] = mapped_column(String, nullable=False, server_default=TicketState.ACTIVE.value)
    completion_summary:Mapped[str | None] = mapped_column(String, nullable=True)

    #check ins -> what the model will get back to user to confirm about 
    check_ins:Mapped[list[str]] = mapped_column(ARRAY(String), nullable=False)

    #contact information
    user:Mapped[str] = mapped_column(String, nullable=False, unique=False, index=True)
    user_contact:Mapped[str] = mapped_column(String, nullable=False, unique=False, index=True)

    #relationships attributes -> Many to Many relationship
    user_id:Mapped[UUID] = mapped_column(ForeignKey('users.id'), nullable=False, unique=False)
    agent_address_id:Mapped[UUID | None] = mapped_column(ForeignKey('agent_address.id'), nullable=True, unique=False)
    user_address_id:Mapped[UUID | None] = mapped_column(ForeignKey('user_address.id'), nullable=True, unique=False)

    #audit attribute -> date when ticket is assigned 
    assigned_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
