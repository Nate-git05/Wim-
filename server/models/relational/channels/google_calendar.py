from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, LargeBinary
from sqlalchemy.orm import Mapped, mapped_column

from server.models.relational.base import Base


class GoogleCalendarConnection(Base):
    __tablename__ = 'google_calendar_connections'

    user_id:Mapped[UUID] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    encrypted_refresh_token:Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    connected_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
