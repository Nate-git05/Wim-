#File for the SQL model for the user's connected email address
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

"""Python class object -> maps to the user's connected email in Postgres"""
class UserEmail(Base):
    __tablename__ = 'user_address' #name of table

    #unique identifier
    id:Mapped[UUID] = mapped_column(Uuid(as_uuid=True),
                                    primary_key=True,
                                    server_default=text('gen_random_uuid()'))

    #address attributes
    email_address:Mapped[str] = mapped_column(String, nullable=False, index=True)

    #relationship attributes
    user_id:Mapped[UUID] = mapped_column(ForeignKey('users.id'), nullable=False, index=True)

    # Legacy OAuth2 attributes. EmailEngine manages credentials for hosted connections.
    access_token:Mapped[str | None] = mapped_column(String, nullable=True)
    refresh_token:Mapped[str | None] = mapped_column(String, nullable=True)

    #audit attributes
    connected_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at:Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    refreshed_at:Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
