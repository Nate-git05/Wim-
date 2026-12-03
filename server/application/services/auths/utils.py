#File for the dependency/helper functions -> auth routes 
from fastapi import Depends
from fastapi.exceptions import HTTPException
from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials
)
from server.dependency.dependencies import (
    get_cache_db,
    get_relational_database
)
from server.models.relational.auths.verifications import (
    Verifications, 
    VerificationState
)
from server.config.database import CacheDatabase
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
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
import json

"""Helper functions -> functions designed for specific task"""
#generates code
def generate_code(length:int=6):
    code = ''.join(random.choices(string.digits, k=length))

    return code #returns 6 digit code 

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
async def verify_user_verification(credentials:Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer)],
                                   session_db:Annotated[AsyncSession, Depends(get_relational_database)],
                                   cache_db:Annotated[CacheDatabase, Depends(get_cache_db)]):
    expire_token = credentials.credentials #strips Bearer -> raw token 
    if not expire_token:
        raise HTTPException(
            status_code=400, 
            detail=''
        )

    #retrieving data from cache 
    try:
        cache_data_str = await cache_db.retrieve(
            cache_key=expire_token
        )

        #check if cache miss -> raises error 
        if not cache_data_str:
            raise ValueError('')
    except ValueError as error:
        raise HTTPException(
            status_code=405, #cache expired -> navigates to login 
            detail=str(error)
        )
    except Exception:
        raise HTTPException(
            status_code=500,
            detail=''
        )

    info_dict = json.loads(cache_data_str) #cast json str -> dict 
    if not isinstance(info_dict, dict):
        raise HTTPException(
            status_code=500, 
            detail=''
        )

    verification_id_str = info_dict.get('verification_id') #retrieving id for user verification
    if not verification_id_str:
        raise HTTPException(
            status_code=500,
            detail=''
        )

    #casting str id -> uuid 
    try:
        verification_id = uuid.UUID(verification_id_str)
    except Exception:
        raise HTTPException(
            status_code=500,
            detail=''
        )

    #query for the user verification
    try:
        user_verification_query = await session_db.execute(select(Verifications).where(
            Verifications.id == verification_id
        ))
        user_verification = user_verification_query.scalar_one_or_none() #returns None or -> verification found 
    except Exception:
        raise HTTPException(
            status_code=500,
            detail=''
        )

    #check if verification was found 
    if not user_verification:
        raise HTTPException(
            status_code=405, #verification cant be found -> navigates to login 
            detail=''
        )

    verification_state = VerificationState(user_verification.verification_state) #str -> enum
    if verification_state == VerificationState.SIGNUP:
        #checking the user info data 
        user_info = info_dict.get('user_info')
        if not isinstance(user_info, dict):
            raise HTTPException(
                status_code=500, 
                detail=''
            )

    #returning data -> injected into route 
    return {
        'verification':user_verification,
        'user_info':user_info if verification_state == VerificationState.SIGNUP else None
    }
