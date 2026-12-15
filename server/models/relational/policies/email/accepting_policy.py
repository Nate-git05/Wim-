#File for the SQL model for accepting policy
from server.models.relational.base import Base
from sqlalchemy import (
    text,
    Uuid, 
    String,
    DateTime,
    ForeignKey
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column
)
from uuid import UUID
from datetime import datetime

"""SQL model defines policy for how agent interacts/accepts emails"""
class EmailAcceptingPolicy(Base):
    __tablename__ = 'email_accepting_policy' #name of table -> Postgres 

    #unique identifier 
    id:Mapped[UUID] = mapped_column(Uuid(as_uuid=True),
                                    primary_key=True,
                                    server_default=text('gen_random_uuid()'))

    #attributes of policy 
    name:Mapped[str] = mapped_column(String, nullable=False, index=True)
    description:Mapped[str] = mapped_column(String, nullable=False)
    instructions:Mapped[str] = mapped_column(String, nullable=False)#agent instructions for policy

    policy_address:Mapped[str] = mapped_column(String, nullable=False, unique=True, index=True) #address name policy tied to

    #relationship attibutes 
    user_id:Mapped[UUID] = mapped_column(ForeignKey('users.id'), nullable=False, unique=False, index=True) #one to many
    agent_address_id:Mapped[UUID | None] = mapped_column(ForeignKey('agent_address.id'), nullable=True, unique=True, index=True) #one to one
    user_address_id:Mapped[UUID | None] = mapped_column(ForeignKey('user_address.id'), nullable=True, index=True, unique=True)

    #audit attributes
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
