#File for the signup route for the user for Wim
from fastapi.routing import APIRouter
from fastapi.exceptions import HTTPException
from fastapi import Depends
from server.dependency.dependencies import (
    get_relational_database, 
    get_cache_db
)
from server.models.relational.users.user import Users
from server.models.relational.auths.verifications import (
    Verifications,
    VerificationState
)
from server.application.schemas.auth.signup import (
    UserSignup
)
from server.config.database import CacheDatabase
from server.application.services.auths.utils import (
    send_email, 
    hash_code,
    generate_code, 
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Annotated
from uuid import UUID

"""global route for the auth routes"""
auth_router = APIRouter(prefix='/auth', tags=['Authentication router for Wim'])

"""Route for the user signup"""
@auth_router.post('/signup', response_model='')
async def user_signup(user_info:UserSignup,
                      session_db:Annotated[AsyncSession, Depends(get_relational_database)],
                      cache_db:Annotated[CacheDatabase, Depends(get_cache_db)],
                      WIM_PRIVATE_KEY:Annotated[UUID, Depends()]):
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

    email_code = generate_code() #verification code for email 
    email_code_hash = hash_code(
        private_key=WIM_PRIVATE_KEY,
        verification_code=email_code
    )

    #building out user verification model 
    new_verification = Verifications(
        
    )