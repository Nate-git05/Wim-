#File for the SQL model for the user authentication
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

#Enum for the state of the authentication 
class AuthenticationState(StrEnum):
    AUTHENTICATED = 'authenticated'
    LOGGED_OUT = 'logged_out'

"""Python class object maps model -> Postgres"""
class Authentications(Base):
    __tablename__ = 'authentications' #name of table -> Postgres

    #unique identifier 
    id:Mapped[UUID] = mapped_column(Uuid(as_uuid=True),
                                    primary_key=True,
                                    server_default=text('gen_random_uuid()'))

    #authentication attributes
    hashed_token:Mapped[str] = mapped_column(String, index=True, unique=True, nullable=False)
    authentication_state:Mapped[str] = mapped_column(String, index=True, nullable=False)
    exp_time:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    #relationship attributes 
    user_id:Mapped[UUID] = mapped_column(ForeignKey('users.id'), nullable=False, unique=False)

    #audit attributes 
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    authenticated_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expired_at:Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)