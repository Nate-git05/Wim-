#File for the SQL model for verifications 
from server.models.relational.base import Base
from sqlalchemy import (
    text,
    Uuid, 
    String,
    Integer,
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

#Enum to define the state of verification 
class VerificationState(StrEnum):
    SIGNUP='signup'
    LOGIN='login'

"""Python class object maps to table -> Postgres"""
class Verifications(Base):
    __tablename__ = 'verifications' #name of table 

    #unique identifier 
    id:Mapped[UUID] = mapped_column(Uuid(as_uuid=True),
                                    primary_key=True, 
                                    server_default=text('gen_random_uuid()'))

    #email attrbutes 
    name:Mapped[str] = mapped_column(String, nullable=False)
    email:Mapped[str] = mapped_column(String, nullable=False)

    #verification attributes 
    code_hash:Mapped[str] = mapped_column(String(length=64), nullable=False)
    attempts:Mapped[int] = mapped_column(Integer, nullable=False)
    verification_state:Mapped[str] = mapped_column(String, nullable=False)

    #relationship attributes 
    user_id:Mapped[UUID | None] = mapped_column(ForeignKey('users.id'), unique=True, index=True, nullable=True)

    #audit attributes 
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
