#File for the SQL model for the user's inbox messages
from server.application.schemas.pages.home.enums import InboxMessageState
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

"""SQL model -> defines a message in the user's inbox"""
class InboxMessage(Base):
    __tablename__ = 'inbox_messages'

    #unique identifier
    id:Mapped[UUID] = mapped_column(Uuid(as_uuid=True),
                                    primary_key=True,
                                    server_default=text('gen_random_uuid()'))

    #message attributes
    name:Mapped[str] = mapped_column(String, nullable=False)
    description:Mapped[str] = mapped_column(String, nullable=False)
    message_type:Mapped[str] = mapped_column(String, nullable=False)
    status:Mapped[str] = mapped_column(String, nullable=False, server_default=InboxMessageState.UNREAD.value)
    completion_summary:Mapped[str | None] = mapped_column(String, nullable=True)

    #relationship attributes
    user_id:Mapped[UUID] = mapped_column(ForeignKey('users.id'), nullable=False, index=True)

    #audit attributes
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text('now()'))
    read_at:Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
