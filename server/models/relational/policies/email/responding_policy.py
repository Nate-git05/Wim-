#File for SQL model for the responding policy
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

"""Defines how the reasoning agent responds accordingly"""
class EmailRespondingPolicy(Base):
    __tablename__ = 'email_responding_policy' #name of table 

    #unique identifier 
    id:Mapped[UUID] = mapped_column(Uuid(as_uuid=True),
                                    primary_key=True, 
                                    server_default=text('gen_random_uuid()'))

    #attributes of the model
    name:Mapped[str] = mapped_column(String)
    description:Mapped[str] = mapped_column()
    instructions:Mapped[str] = mapped_column() #formalized instructions for the policy

    #relationship attributes 
    user_id:Mapped[UUID] = mapped_column(ForeignKey('users.id'), nullable=False, unique=False, index=True) 
    agent_id_address:Mapped[UUID | None] = mapped_column(ForeignKey('agent_address.id'), nullable=True, unique=True)
    user_id_address:Mapped[UUID | None] = mapped_column(ForeignKey('user_address.id'), nullable=True, unique=True)

    #audit attributes 
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
