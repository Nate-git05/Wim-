#File for the SQL model for the conversation thread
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
from uuid import UUID
from datetime import datetime

"""defined class for the SQL object for out stored email thread"""
class ConversationThread(Base):
    __tablename__ = 'conversation_thread' #table in Postgres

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

    #audit attributes 
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
