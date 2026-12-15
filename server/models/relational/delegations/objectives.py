#File for the SQL model for the user made objective 
from server.models.relational.base import Base
from sqlalchemy import (
    text, 
    Uuid, 
    String, 
    ForeignKey,
    DateTime
)
from sqlalchemy.orm import (
    Mapped, 
    mapped_column
)
from sqlalchemy.dialects.postgresql import ARRAY
from datetime import datetime
from uuid import UUID
from enum import StrEnum

#states for a delegated objective
class ObjectiveState(StrEnum):
    ACTIVE='ACTIVE'
    COMPLETED='COMPLETED'
    CANCELED='CANCELED'
    HANDED_BACK='HANDED_BACK'

"""SQL object for the user created objective"""
class Objective(Base):
    __tablename__ = 'objectives' #name for the table -> Postgres

    #unique identifier 
    id:Mapped[UUID] = mapped_column(Uuid(as_uuid=True),
                                    primary_key=True,
                                    server_default=text('gen_random_uuid()'))

    #attributes of the model 
    name:Mapped[str] = mapped_column(String, nullable=False)
    objective:Mapped[str] = mapped_column(String, nullable=False)
    instructions:Mapped[str] = mapped_column(String, nullable=False)

    #completion attributes
    status:Mapped[str] = mapped_column(String, nullable=False, server_default=ObjectiveState.ACTIVE.value)
    completion_summary:Mapped[str | None] = mapped_column(String, nullable=True)

    #contact attributes 
    user:Mapped[str] = mapped_column(String, nullable=False)
    contact_user:Mapped[str] = mapped_column(String, nullable=False)
    contacts_emails_to:Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)

    #list of needed confirmations 
    confirmations_lst:Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)

    #relationship attributes 
    user_id:Mapped[UUID] = mapped_column(ForeignKey('users.id'), nullable=False, unique=False, index=True)
    agent_address_id:Mapped[UUID | None] = mapped_column(ForeignKey('agent_address.id'), nullable=True, unique=False, index=True)
    user_address_id:Mapped[UUID | None] = mapped_column(ForeignKey('user_address.id'), nullable=True, unique=False, ) 

    #audit attributes 
    assigned_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    canceled_at:Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    handed_back_at:Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
