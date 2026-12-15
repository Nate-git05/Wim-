#File for the SQL model for the agent address 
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
from uuid import UUID
from datetime import datetime 
from enum import StrEnum

#Enum for the different states for Agent Inbox
class AddressState(StrEnum):
    ACTIVE='ACTIVE'
    DEACTIVATED='DEACTIVATED'

"""Python class object -> maps to agent address in Postgres"""
class AgentAddress(Base):
    __tablename__ = 'agent_address' #name of table 

    #unique identifier 
    id:Mapped[UUID] = mapped_column(Uuid(as_uuid=True),
                                    primary_key=True,
                                    server_default=text('gen_random_uuid()'))

    #address attributes 
    display_name:Mapped[str] = mapped_column(String, nullable=False)
    agent_inbox_id:Mapped[str | None] = mapped_column(String, nullable=True, unique=True) #ID for agent mail inbox 
    domain:Mapped[str] = mapped_column(String, nullable=False)

    #state of the address 
    address_state:Mapped[str] = mapped_column(String, nullable=False)
    
    #relationship attributes 
    user_id:Mapped[str] = mapped_column(ForeignKey('users.id'), unique=True, nullable=False, index=True)

    #audit attributes 
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_active:Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)