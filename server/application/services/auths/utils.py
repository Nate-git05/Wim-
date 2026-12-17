#File for the dependency/helper functions -> auth routes 
from fastapi import Depends
from fastapi.exceptions import HTTPException
from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials
)
from server.dependency.dependencies import (
    get_cache_db,
    get_relational_database,
    get_wim_private_key
)
from server.models.relational.auths.verifications import (
    Verifications, 
    VerificationState
)
from server.models.relational.auths.authentications import (
    Authentications, 
    AuthenticationState
)
from server.models.relational.users.user import Users
from server.config.database import CacheDatabase
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
import string 
import random
from aiohttp import (
    ClientSession,
    ClientError
)
import hmac 
import hashlib
import uuid 
from typing import Annotated
from datetime import datetime, timezone
from urllib.parse import quote
import json

"""Helper functions -> functions designed for specific task"""
#generates code
def generate_code(length:int=6):
    code = ''.join(random.choices(string.digits, k=length))

    return code #returns 6 digit code 

def verification_email_submit_url(email_engine_info:dict) -> str:
    base_url = email_engine_info.get('email_engine_url')
    account_id = email_engine_info.get('email_engine_id')
    if not base_url or not account_id:
        raise HTTPException(status_code=503, detail='Verification email is not configured.')
    return f'{base_url.rstrip("/")}/v1/account/{quote(str(account_id), safe="")}/submit'


#sends email
async def send_email(url:str,
                     headers:dict,
                     data:str,
                     http_client:ClientSession):
    #request made to send email -> email engine api
    try:
        async with http_client.post(
            url=url, 
            headers=headers,
            data=data
        ) as response:
            #checking status of response 
            if response.status < 200 or response.status >= 300:
                raise ClientError('Unable to send the verification email. Please try again.')

            _ = await response.json() #reading data -> cleans socket
    except ClientError as error:
        raise error 

#generates hash for the code 
def hash_code(private_key:uuid.UUID, 
              verification_code:str | uuid.UUID):
    hashed_digest = hmac.new(
        key=private_key.bytes,
        msg=verification_code.encode('utf-8') if type(verification_code) == str else verification_code.bytes,
        digestmod=hashlib.sha256
    ).hexdigest()

    return hashed_digest #returns hexidecimal hash

""""Dependency function -> injects value into fastapi route"""
#verifies the verification object 
async def verify_user_verification(credentials:Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())],
                                   session_db:Annotated[AsyncSession, Depends(get_relational_database)],
                                   cache_db:Annotated[CacheDatabase, Depends(get_cache_db)]):
    expire_token = credentials.credentials #strips Bearer -> raw token 
    if not expire_token:
        raise HTTPException(
            status_code=400, 
            detail='A verification token is required.'
        )

    #retrieving data from cache 
    try:
        cache_data_str = await cache_db.retrieve(
            cache_key=expire_token
        )

        #check if cache miss -> raises error 
        if not cache_data_str:
            raise ValueError('Your verification session has expired. Please request a new code.')
    except ValueError as error:
        raise HTTPException(
            status_code=405, #cache expired -> navigates to login 
            detail=str(error)
        )
    except Exception:
        raise HTTPException(
            status_code=500,
            detail='Unable to load your verification session. Please try again.'
        )

    info_dict = json.loads(cache_data_str) #cast json str -> dict 
    if not isinstance(info_dict, dict):
        raise HTTPException(
            status_code=500, 
            detail='Unable to read your verification session. Please restart verification.'
        )

    verification_id_str = info_dict.get('verification_id') #retrieving id for user verification
    if not verification_id_str:
        raise HTTPException(
            status_code=500,
            detail='Unable to read your verification session. Please restart verification.'
        )

    #casting str id -> uuid 
    try:
        verification_id = uuid.UUID(verification_id_str)
    except Exception:
        raise HTTPException(
            status_code=500,
            detail='Unable to read your verification session. Please restart verification.'
        )

    #query for the user verification
    try:
        user_verification_query = await session_db.execute(select(Verifications).where(
            Verifications.id == verification_id
        ).with_for_update())
        user_verification = user_verification_query.scalar_one_or_none() #returns None or -> verification found 
    except Exception:
        raise HTTPException(
            status_code=500,
            detail='Unable to look up your verification. Please try again.'
        )

    #check if verification was found 
    if not user_verification:
        raise HTTPException(
            status_code=405, #verification cant be found -> navigates to login 
            detail='Your verification session is no longer available. Please request a new code.'
        )

    verification_state = VerificationState(user_verification.verification_state) #str -> enum
    if verification_state == VerificationState.SIGNUP:
        #checking the user info data 
        user_info = info_dict.get('user_info')
        if not isinstance(user_info, dict):
            raise HTTPException(
                status_code=500, 
                detail='Unable to load your signup details. Please restart signup.'
            )

    #returning data -> injected into route 
    return {
        'verification':user_verification,
        'user_info':user_info if verification_state == VerificationState.SIGNUP else None
    }

#authenticating user session 
async def authenticate_user_session(credentials:Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())],
                                    session_db:Annotated[AsyncSession, Depends(get_relational_database)],
                                    WIM_SERVER_KEY:Annotated[uuid.UUID, Depends(get_wim_private_key)]):
    raw_token_str = credentials.credentials #strips raw token hash
    if not raw_token_str:
        raise HTTPException(
            status_code=400,
            detail='An authentication token is required.'
        )

    #casting token hash str -> uuid
    try:
        raw_token = uuid.UUID(raw_token_str)
    except Exception:
        raise HTTPException(
            status_code=400,
            detail='The authentication token is invalid.'
        )

    #hashing the raw token 
    token_hash = hash_code(
        private_key=WIM_SERVER_KEY,
        verification_code=raw_token
    )

    #querying session auth -> hashed token
    try:
        user_session_query = await session_db.execute(select(Authentications).where(and_(
            Authentications.hashed_token == token_hash,
            Authentications.authentication_state == AuthenticationState.AUTHENTICATED.value
        )))
        user_session = user_session_query.scalar_one_or_none()
    except Exception:
        raise HTTPException(
            status_code=500, 
            detail='Unable to look up your session. Please try again.'
        )

    #session not found -> redirect to login 
    if not user_session:
        raise HTTPException(
            status_code=405, 
            detail='Your session is no longer active. Please sign in again.'
        )

    is_expired = datetime.now(timezone.utc) > user_session.exp_time  #check if token expired 
    try:
        user_query = await session_db.execute(select(Users).where(
            Users.id == user_session.user_id
        ))
        user = user_query.scalar_one_or_none() #returns first user found -> else returns None
    except Exception:
        raise HTTPException(
            status_code=500,
            detail='Unable to load your account. Please try again.'
        )

    #check if user found or -> session expired 
    if is_expired or (not user):
        try:
            #updating session attributes 
            user_session.authentication_state = AuthenticationState.LOGGED_OUT.value
            user_session.expired_at = datetime.now(timezone.utc)

            await session_db.commit() #commiting update transaction 
        except Exception:
            await session_db.rollback()
            raise HTTPException(
                status_code=500,
                detail='Unable to close your session. Please try again.'
            )

        #exception raised -> redirects user 
        raise HTTPException(
            status_code=405, #redirects to login
            detail='Your session is no longer active. Please sign in again.'
        )

    #updating session attributes 
    try:
        user_session.authenticated_at = datetime.now(timezone.utc)
        await session_db.commit()
    except Exception:
        await session_db.rollback()
        raise HTTPException(
            status_code=500,
            detail='Unable to update your session. Please try again.'
        )

    return user #returning user object 

#dependency -> logs the user out 
async def log_user_out(user:Annotated[Users, Depends(authenticate_user_session)],
                       credentials:Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())],
                       session_db:Annotated[AsyncSession, Depends(get_relational_database)], 
                       WIM_PRIVATE_KEY:Annotated[uuid.UUID, Depends(get_wim_private_key)]):
    raw_token_str = credentials.credentials #stripping raw token 
    if not raw_token_str:
        raise HTTPException(
            status_code=400,
            detail='An authentication token is required.'
        )

    #casting str -> uuid 
    try:
        raw_token = uuid.UUID(raw_token_str)
    except Exception:
        raise HTTPException(
            status_code=400,
            detail='The authentication token is invalid.'
        )

    #hash the raw token 
    token_hash = hash_code(
        private_key=WIM_PRIVATE_KEY,
        verification_code=raw_token
    )

    #query for user session
    try:
        user_session_query = await session_db.execute(select(Authentications).where(and_(
            Authentications.hashed_token == token_hash,
            Authentications.authentication_state == AuthenticationState.AUTHENTICATED.value
        )))
        user_session = user_session_query.scalar_one_or_none()
    except Exception:
        raise HTTPException(
            status_code=400,
            detail='Unable to look up your session. Please try again.'
        )

    #check if user session -> redirects login if not found 
    if not user_session:
        raise HTTPException(
            status_code=405,
            detail='Your session is no longer active. Please sign in again.'
        )

    #updating session/user attributes 
    try:
        user_session.authentication_state = AuthenticationState.LOGGED_OUT.value
        user_session.expired_at = datetime.now(timezone.utc)
        user.logged_out = datetime.now(timezone.utc)

        await session_db.commit()
    except Exception: 
        await session_db.rollback()
        raise HTTPException(
            status_code=500,
            detail='Unable to sign you out. Please try again.'
        )

    return f'{user.first_name}' #returns name of user
