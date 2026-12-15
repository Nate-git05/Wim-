#File for the SQL model for the conversation thread
from server.models.relational.base import Base
from sqlalchemy import (
    text, 
    Uuid, 
    String, 
    ForeignKey,
    DateTime,
    CheckConstraint
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column
)
from uuid import UUID
from datetime import datetime

"""defined class for the SQL object for out stored email thread"""
class ConversationThread(Base):
    __tablename__ = 'conversation_thread' #table in Postgres
    __table_args__ = (
        CheckConstraint('ticket_id IS NULL OR objective_id IS NULL', name='conversation_thread_one_delegation'),
    )

    #unique identifier 
    id:Mapped[UUID] = mapped_column(Uuid(as_uuid=True),
                                    primary_key=True,
                                    server_default=text('gen_random_uuid()'))

    #attributes of the model 
    thread_id:Mapped[str] = mapped_column(String, nullable=False, unique=True, index=True)
    
    #relationships of the model
    user_id:Mapped[UUID] = mapped_column(ForeignKey('users.id'), nullable=False, unique=False)
    agent_address_id:Mapped[UUID] = mapped_column(ForeignKey('agent_address.id'), nullable=False, unique=False)
    user_address_id:Mapped[UUID | None] = mapped_column(ForeignKey('user_address.id'), nullable=True, unique=False)
    ticket_id:Mapped[UUID | None] = mapped_column(ForeignKey('tickets.id'), nullable=True, index=True)
    objective_id:Mapped[UUID | None] = mapped_column(ForeignKey('objectives.id'), nullable=True, index=True)

    #audit attributes 
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
