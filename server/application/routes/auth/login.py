#File for the auth login/logout routes 
from fastapi.exceptions import HTTPException
from fastapi import Depends
from server.application.routes.auth.onboard.signup import auth_router
from server.dependency.dependencies import (
    get_relational_database,
    get_cache_db,
    get_email_engine_info,
    get_email_configuration,
    get_http_client,
    get_wim_private_key
)
from server.models.relational.users.user import Users
from server.models.relational.auths.verifications import (
    Verifications, 
    VerificationState
)
from server.application.schemas.auth.login import (
    UserLogin,
    LoginResponse, 
    LogOutResponse
)
from server.application.services.auths.utils import (
    send_email,
    hash_code,
    generate_code,
    log_user_out,
    verification_email_submit_url
)
from server.config.database import (
    CacheDatabase, 
    CacheValueType
)
from sqlalchemy import select, and_, delete
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Annotated
from datetime import datetime, timezone
from aiohttp import (
    ClientSession, 
    ClientError
)
import uuid
import json

"""Route for the user to login"""
@auth_router.post('/login', response_model=LoginResponse)
async def user_login(user_info:UserLogin, 
                     session_db:Annotated[AsyncSession, Depends(get_relational_database)],
                     cache_db:Annotated[CacheDatabase, Depends(get_cache_db)],
                     email_engine_info:Annotated[dict, Depends(get_email_engine_info)],
                     email_template:Annotated[dict[str, str], Depends(get_email_configuration)],
                     http_client:Annotated[ClientSession, Depends(get_http_client)],
                     WIM_PRIVATE_KEY:Annotated[uuid.UUID,Depends(get_wim_private_key)]):
    #query for the existing user 
    try:
        existing_user_query = await session_db.execute(select(Users).where(and_(
            Users.username == user_info.username,
            Users.email == str(user_info.email)
        )).with_for_update(key_share=True))
        existing_user = existing_user_query.scalar_one_or_none()
    except Exception:
        raise HTTPException(
            status_code=500,
            detail='Unable to look up your account. Please try again.'
        )

    #check if user not found 
    if not existing_user:
        raise HTTPException(
            status_code=400,
            detail='The username and email address do not match an account.'
        )

    email_code = generate_code() #email six digit code 
    code_hash = hash_code(
        private_key=WIM_PRIVATE_KEY,
        verification_code=email_code
    )

    #building verification object 
    user_verification = Verifications(
        name=f'{existing_user.first_name} {existing_user.last_name}',
        email=existing_user.email,
        code_hash=code_hash,
        attempts=0,
        verification_state=VerificationState.LOGIN,
        user_id=existing_user.id,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc)
    )

    #staging/flushing verification object 
    try:
        # A new login code supersedes any earlier challenge for this user.
        await session_db.execute(delete(Verifications).where(Verifications.user_id == existing_user.id))
        session_db.add(user_verification)
        await session_db.flush()
    except Exception:
        await session_db.rollback()
        raise HTTPException(
            status_code=500,
            detail='Unable to create a login verification. Please try again.'
        )

    #email engine data 
    EMAIL_ENGINE_ACCESS_TOKEN = email_engine_info.get('email_engine_access_token')

    #params for the email engine API
    URL = verification_email_submit_url(email_engine_info)
    headers = {
        'Content-Type':'application/json',
        'Authorization':f'Bearer {EMAIL_ENGINE_ACCESS_TOKEN}'
    }
    data = json.dumps(
        {
            'to':[
                {
                    'name':user_verification.name,
                    'address':user_verification.email
                }
            ],
            'subject':'Your Wim sign-in code',
            'text':email_template.get('email_text').format(verification_code=email_code),
            'html':email_template.get('email_html').format(verification_code=email_code)
        }
    )

    #email code to user -> via email engine
    try:
        await send_email(
            url=URL, 
            headers=headers,
            data=data, 
            http_client=http_client
        )
    except ClientError as error:
        await session_db.rollback()
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )

    #cache key/ expire token 
    exp_token = uuid.uuid4() #expiring token 
    cache_key = str(exp_token)
    try:
        cache_data = json.dumps(
            {
                'verification_id':str(user_verification.id)
            }
        )

        #inserting data -> cache 
        await cache_db.insert(
            key=cache_key,
            value=cache_data,
            value_type=CacheValueType.VERIFICATION
        )
        await session_db.commit() #commiting transaction -> Postgres
    except Exception:
        await session_db.rollback()
        raise HTTPException(
            status_code=500,
            detail='Unable to save the login verification. Please try again.'
        )

    #response to client side 
    return LoginResponse(
        exp_token=str(exp_token),
        response='Check your email for your Wim sign-in code.'
    )

"""Route for the user to logout"""
@auth_router.patch('/logout', response_model=LogOutResponse)
async def user_logout(name:Annotated[str, Depends(log_user_out)]):
    return LogOutResponse(
        response=f'You’ve been signed out, {name}.'
    )
