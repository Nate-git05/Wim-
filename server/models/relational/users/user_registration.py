#File for the SQL model for the user registration
from server.models.relational.base import Base
from sqlalchemy import (
    Uuid, 
    String,
    DateTime
)
from sqlalchemy.orm import (
    Mapped, 
    mapped_column
)
from uuid import UUID, uuid4
from datetime import datetime

#Python object maps -> Postgres table 
class Registration(Base):
    __tablename__ = 'user_registration' #name of table in Postgres

    #defining attributes of the table
    id:Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    first_name:Mapped[str] = mapped_column(String(length=50), nullable=False)
    last_name:Mapped[str] = mapped_column(String(length=50), nullable=False)

    #contact information 
    email:Mapped[str] = mapped_column(String, unique=True, nullable=True, index=True)
    phonenumber:Mapped[str] = mapped_column(String, unique=True, nullable=False, index=True)

    #audit information 
    registered_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
