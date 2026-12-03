#File for the signup route for the user for Wim
from fastapi.routing import APIRouter
from fastapi.exceptions import HTTPException
from fastapi import Depends
from server.dependency.dependencies import get_relational_database
from server.models.relational.users.user import Users
from server.application.schemas.auth.signup import (
    UserSignup
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Annotated

"""global route for the auth routes"""
auth_router = APIRouter(prefix='/auth', tags=['Authentication router for Wim'])

"""Route for the user signup"""
@auth_router.post('/signup', response_model='')
async def user_signup(user_info:UserSignup,
                      session_db:Annotated[AsyncSession, Depends(get_relational_database)]):
    #database query for the existing user
    try:
        existing_user_query = await session_db.execute(select(Users).where(
            Users.email == str(user_info.email)
        ))
        existing_user = existing_user_query.scalar_one_or_none()
    except Exception:
        raise HTTPException(
            status_code=500, 
            detail=''
        )

    #check user exists -> raises error
    if existing_user:
        raise HTTPException(
            status_code=400,
            detail=''
        )

    