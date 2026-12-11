#File for the SQL model for the user made objective 
from server.config.configuration import Base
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

    #contact attributes 
    user:Mapped[str] = mapped_column(String, nullable=False)
    contact_user:Mapped[str] = mapped_column(String, nullable=False)

    #list of needed confirmations 
    confirmations_lst:Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)

    #relationship attributes 
    user_id:Mapped[UUID] = mapped_column(ForeignKey('users.id'), nullable=False, unique=False, index=True)
    agent_address_id:Mapped[UUID | None] = mapped_column(ForeignKey('agent_address.id'), nullable=True, unique=False, index=True)
    user_address_id:Mapped[UUID | None] = mapped_column(ForeignKey('user_address.id'), nullable=True, unique=False, ) 

    #audit attributes 
    assigned_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)