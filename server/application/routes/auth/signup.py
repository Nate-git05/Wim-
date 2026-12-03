#File for the signup route for the user for Wim
from fastapi.routing import APIRouter
from fastapi.exceptions import HTTPException
from fastapi import Depends
from server.dependency.dependencies import (
    get_relational_database, 
    get_cache_db,
    get_wim_private_key,
    get_email_engine_info,
    get_email_configuration,
    get_http_client
)
from server.models.relational.users.user import Users
from server.models.relational.auths.verifications import (
    Verifications,
    VerificationState
)
from server.application.schemas.auth.signup import (
    UserSignup,
    SignupResponse
)
from server.config.database import (
    CacheDatabase, 
    CacheValueType
)
from server.application.services.auths.utils import (
    send_email, 
    hash_code,
    generate_code, 
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Annotated
from datetime import datetime, timedelta, timezone
from aiohttp import (
    ClientSession, 
    ClientError
)
from uuid import UUID, uuid4
import json

"""global route for the auth routes"""
auth_router = APIRouter(prefix='/auth', tags=['Authentication router for Wim'])

"""Route for the user signup"""
@auth_router.post('/signup', response_model=SignupResponse)
async def user_signup(user_info:UserSignup,
                      session_db:Annotated[AsyncSession, Depends(get_relational_database)],
                      cache_db:Annotated[CacheDatabase, Depends(get_cache_db)],
                      http_client:Annotated[ClientSession, Depends(get_http_client)],
                      email_engine_info:Annotated[dict, Depends(get_email_engine_info)],
                      email_template:Annotated[dict[str, str], Depends(get_email_configuration)],
                      WIM_PRIVATE_KEY:Annotated[UUID, Depends(get_wim_private_key)]):
    #database query for the existing user
    try:
        existing_user_query = await session_db.execute(select(Users).where(
            Users.email == str(user_info.email)
        ))
        existing_user = existing_user_query.scalar_one_or_none()
    except Exception:
        raise HTTPException(
            status_code=500, 
            detail='Unable to check for an existing account. Please try again.'
        )

    #check user exists -> raises error
    if existing_user:
        raise HTTPException(
            status_code=400,
            detail='An account with this email address already exists.'
        )

    email_code = generate_code() #verification code for email 
    email_code_hash = hash_code(
        private_key=WIM_PRIVATE_KEY,
        verification_code=email_code
    )

    #building out user verification model 
    new_verification = Verifications(
        name=f'{user_info.first_name} {user_info.last_name}',
        email=str(user_info.email),
        code_hash=email_code_hash,
        attempts=0,
        verification_state=VerificationState.SIGNUP.value,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc)
    )

    #staging/flushing verification object 
    try:
        session_db.add(new_verification)
        await session_db.flush()
    except Exception:
        await session_db.rollback()
        raise HTTPException(
            status_code=500,
            detail='Unable to create a signup verification. Please try again.'
        )

    exp_token = uuid4()
    cache_key = str(exp_token) #cache key for user info 
    try:
        #str data -> holds onto the cache 
        cache_value = json.dumps(
            {
                'verification_id':str(new_verification.id),
                'user_info': {
                    'first_name':user_info.first_name,
                    'last_name':user_info.last_name,
                    'email':str(user_info.email)
                }
            }
        )

        #committing data -> to database
        await cache_db.insert(
            key=cache_key,
            value=cache_value,
            value_type=CacheValueType.VERIFICATION
        )
    except Exception:
        await session_db.rollback()
        raise HTTPException(
            status_code=500,
            detail='Unable to save the signup verification. Please try again.'
        )

    #getting email engine data 
    EMAIL_ENGINE_ID = email_engine_info.get('email_engine_id')
    EMAIL_ENGINE_ACCESS_TOKEN = email_engine_info.get('email_engine_access_token')

    try:
        #configuring email engine API params 
        URL = f'https://emailengine.example.com/v1/account/{EMAIL_ENGINE_ID}/submit'
        headers = {
            'Content-Type':'application/json',
            'Authorization':f'Bearer {EMAIL_ENGINE_ACCESS_TOKEN}'
        }
        data = json.dumps(
            {
                'to':[
                    {
                        'name':f'{user_info.first_name} {user_info.last_name}',
                        'address':user_info.email
                    }
                ],
                'subject':'Your Wim verification code',
                'text':email_template.get('email_text').format(verification_code=email_code),
                'html':email_template.get('email_html').format(verification_code=email_code)
            }
        )

        #helper sends email -> via email engine API
        await send_email(
            url=URL,
            headers=headers,
            data=data,
            http_client=http_client
        )
    except ClientError:
        await session_db.rollback()
        raise HTTPException(
            status_code=500,
            detail='Unable to send the verification email. Please try again.'
        )

    try:
        await session_db.commit()
    except Exception:
        await session_db.rollback()
        raise HTTPException(
            status_code=500,
            detail='Unable to save the signup verification. Please try again.'
        )

    #returning info to client 
    return SignupResponse(
        response='Check your email for your Wim verification code.',
        exp_token=cache_key
    )
