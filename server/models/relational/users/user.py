#File for the SQL model for the user 
from server.models.relational.base import Base
from sqlalchemy import (
    text,
    Uuid, 
    String, 
    DateTime
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column
)
from uuid import UUID
from datetime import datetime

"""Python User class -> maps to table in Postgres"""
class Users(Base):
    __tablename__ = 'users' #name of table in postgres 

    #unique identifier 
    id:Mapped[UUID] = mapped_column(Uuid(as_uuid=True), 
                                    primary_key=True, 
                                    server_default=text("gen_random_uuid()"))

    #personal attributes 
    first_name:Mapped[str] = mapped_column(String(length=50), nullable=False)
    last_name:Mapped[str] = mapped_column(String(length=50), nullable=False)

    #queryable attributes 
    email:Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    username:Mapped[str | None] = mapped_column(String, nullable=True, unique=True, index=True)

    #audit attributes 
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    #session logged out 
    logged_out:Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
