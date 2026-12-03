#File for the route for the user registration
from fastapi.routing import APIRouter
from fastapi.exceptions import HTTPException
from fastapi import Depends
from server.dependency.dependencies import get_relational_database
from server.landing.schemas.register import (
    UserRegistration,
    RegistrationResponse
)
from server.models.relational.users.user_registration import Registration
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from typing import Annotated
from datetime import datetime, timezone

"""global router for the landing page"""
landing_router = APIRouter(prefix='/landing', tags=['Router for the Wim landing page'])

"""Route for the user to register for Wim"""
@landing_router.post('/register', response_model=RegistrationResponse)
async def register_user(user_info:UserRegistration,
                        session_db:Annotated[AsyncSession, Depends(get_relational_database)]):
    try:
        registered_user_query = await session_db.execute(select(Registration).where(and_(
            Registration.email == str(user_info.email),
            Registration.phonenumber == str(user_info.phonenumber)
        )))
        registered_user = registered_user_query.scalar_one_or_none() #gets first item found -> returns none if not found
    except Exception:
        raise HTTPException(
            status_code=500,
            detail='Unable to check your registration. Please try again.'
        )

    #check if user already registered 
    if registered_user:
        raise HTTPException(
            status_code=400,
            detail='A registration with this email address and phone number already exists.'
        )

    #creating new user registration object 
    new_user_registration = Registration(
        first_name=user_info.first_name,
        last_name=user_info.last_name,
        email=str(user_info.email),
        phonenumber=str(user_info.phonenumber),
        registered_at=datetime.now(timezone.utc)
    )

    #staging/commiting new registered user 
    try:
        session_db.add(new_user_registration)
        await session_db.commit()
    except Exception:
        await session_db.rollback()
        raise HTTPException(
            status_code=500,
            detail='Unable to save your registration. Please try again.'
        )

    #returning response to client
    return RegistrationResponse(
        response='Thank you for registering for Wim.'
    )