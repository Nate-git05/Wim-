#File for the verification routes for the user 
from fastapi.exceptions import HTTPException
from fastapi import Depends
from server.application.routes.auth.onboard.signup import auth_router
from server.dependency.dependencies import (
    get_relational_database,
    get_wim_private_key, 
    get_email_configuration, 
    get_email_engine_info,
    get_http_client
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
from server.models.graph.users.user_channel import Channels
from server.application.services.auths.utils import (
    verify_user_verification, 
    generate_code,
    hash_code,
    send_email
)
from server.application.schemas.auth.onboard.verify import (
    UserVerification,
    VerificationResponse,
    UpdatedCodeResponse
)
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Annotated
from uuid import UUID, uuid4
from aiohttp import (
    ClientSession, 
    ClientError
)
from datetime import datetime, timezone, timedelta
import json

"""Route to verify user code"""
@auth_router.post('/verify', response_model=VerificationResponse)
async def verify_user_code(user_info:UserVerification, 
                           info_dict:Annotated[dict, Depends(verify_user_verification)],
                           session_db:Annotated[AsyncSession, Depends(get_relational_database)],
                           http_client:Annotated[ClientSession, Depends(get_http_client)],
                           email_engine_info:Annotated[dict, Depends(get_email_engine_info)],
                           email_template:Annotated[dict[str, str], Depends(get_email_configuration)],
                           WIM_PRIVATE_KEY:Annotated[UUID, Depends(get_wim_private_key)],
                           ATTEMPTS_MAX:int=3):
    hashed_digest = hash_code(
        private_key=WIM_PRIVATE_KEY, 
        verification_code=user_info.user_code
    )

    #retrieving verification record -> info dict 
    verification:Verifications = info_dict.get('verification')
    if verification.code_hash != hashed_digest:
        verification.attempts += 1 #incrementing attempts 

        #check if user exceed attempt max 
        if verification.attempts == ATTEMPTS_MAX:
            new_user_code = generate_code()
            new_hashed_digest = hash_code(
                private_key=WIM_PRIVATE_KEY,
                verification_code=new_user_code
            )

            #email engine data 
            EMAIL_ENGINE_ID = email_engine_info.get('email_engine_id')
            EMAIL_ENGINE_ACCESS_TOKEN = email_engine_info.get('email_engine_access_token')

            #params for the email engine API 
            URL = f'https://emailengine.example.com/v1/account/{EMAIL_ENGINE_ID}/submit'
            headers = {
                'Content-Type':'application/json',
                'Authorization':f'Bearer {EMAIL_ENGINE_ACCESS_TOKEN}'
            }
            data = json.dumps(
                {
                    'to':[
                        {
                            'name':verification.name,
                            'address':verification.email
                        }
                    ],
                    'subject':'Your new Wim verification code',
                    'text':email_template.get('email_html').format(verification_code=new_user_code),
                    'html':email_template.get('email_html').format(verification_code=new_user_code)
                }
            )

            #sending email request -> email engine 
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

            try:
                verification.code_hash = new_hashed_digest
                verification.attempts = 0
                verification.updated_at = datetime.now(timezone.utc)
                await session_db.commit()
            except Exception:
                await session_db.rollback()
                raise HTTPException(
                    status_code=500,
                    detail='Unable to save a new verification code. Please try again.'
                )

            #raises error -> code mismatch/code update 
            raise HTTPException(
                status_code=400,
                detail='Too many incorrect attempts. Check your email for a new Wim verification code.'
            )

        #updating verification attributes 
        try:
            verification.updated_at = datetime.now(timezone.utc)
            await session_db.commit() #commiting transaction
        except Exception:
            await session_db.rollback()
            raise HTTPException(
                status_code=500, 
                detail='Unable to record the verification attempt. Please try again.'
            )

        #exception -> code entered mismatched 
        raise HTTPException(
            status_code=400,
            detail='Incorrect verification code. Please try again.'
        )

    verification_state = VerificationState(verification.verification_state) #state str -> enum 
    if verification_state == VerificationState.SIGNUP:
        user_info_dict:dict = info_dict.get('user_info') #info dict for user signup info 

        #new user object 
        new_user = Users(
            first_name=user_info_dict.get('first_name'), 
            last_name=user_info_dict.get('last_name'),
            email=user_info_dict.get('email'),
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc)
        )

        #staging/flushing new user 
        try:
            session_db.add(new_user)
            await session_db.flush() #populates the ID field 
        except Exception:
            await session_db.rollback()
            raise HTTPException(
                status_code=500,
                detail='Unable to create your account. Please try again.'
            )

        verification.user_id = new_user.id #setting user id -> verification

    #generating authentication token hash 
    token = uuid4() 
    hashed_token = hash_code(
        private_key=WIM_PRIVATE_KEY,
        verification_code=token
    )

    #creating authentication record 
    user_authentication = Authentications(
        hashed_token=hashed_token,
        authentication_state=AuthenticationState.AUTHENTICATED.value,
        exp_time=datetime.now(timezone.utc) + timedelta(days=60),
        user_id=verification.user_id,
        created_at=datetime.now(timezone.utc),
        authenticated_at=datetime.now(timezone.utc)
    )

    #staging/commiting session 
    try:
        verification.updated_at = datetime.now(timezone.utc) #last update for the verification 
        session_db.add(user_authentication)

        #defining users channel node -> Neo4j
        user_channel = Channels(
            user_id=verification.user_id,
            name=verification.name,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc)
        )
        await user_channel.save() #saving node to neo4j

        await session_db.commit()
    except Exception:
        await session_db.rollback()
        raise HTTPException(
            status_code=500,
            detail='Unable to complete authentication. Please try again.'
        )

    #returning response to client 
    return VerificationResponse(
        token=str(token),
        response='Your verification code was accepted.'
    )

"""Route for the user to update code -> send new one"""
@auth_router.patch('/code', response_model=UpdatedCodeResponse)
async def update_verification_code(info_dict:Annotated[dict, Depends(verify_user_verification)],
                                   session_db:Annotated[AsyncSession, Depends(get_relational_database)],
                                   http_client:Annotated[ClientSession, Depends(get_http_client)],
                                   email_template:Annotated[dict[str, str], Depends(get_email_configuration)],
                                   email_engine_info:Annotated[dict, Depends(get_email_engine_info)],
                                   WIM_PRIVATE_KEY:Annotated[UUID, Depends(get_wim_private_key)]):
    verification:Verifications = info_dict.get('verification') #verification record 

    #setting new code for verification 
    new_user_code = generate_code()
    hashed_code = hash_code(
        private_key=WIM_PRIVATE_KEY,
        verification_code=new_user_code
    )

    #email engine attributes 
    EMAIL_ENGINE_ID = email_engine_info.get('email_engine_id')
    EMAIL_ENGINE_ACCESS_TOKEN = email_engine_info.get('email_engine_access_token')

    #sending email -> email engine API 
    URL = f'https://emailengine.example.com/v1/account/{EMAIL_ENGINE_ID}/submit'
    headers = {
        'Content-Type':'application/json',
        'Authorization':f'Bearer {EMAIL_ENGINE_ACCESS_TOKEN}'
    }
    data = json.dumps(
        {
            'to':[
                {
                    'name':verification.name,
                    'address':verification.email
                }
            ],
            'subject':'Your new Wim verification code',
            'text':email_template.get('email_text').format(verification_code=new_user_code),
            'html':email_template.get('email_html').format(verification_code=new_user_code)
        }
    )

    #request made to email engine api
    try:

        await send_email(
            url=URL,
            headers=headers,
            data=data,
            http_client=http_client
        )
    except ClientError as error:
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )

    try:
        #updating attributes -> verification model
        verification.code_hash = hashed_code
        verification.attempts = 0
        verification.updated_at = datetime.now(timezone.utc)

        await session_db.commit() #commiting transaction
    except Exception:
        await session_db.rollback()
        raise HTTPException(
            status_code=500,
            detail='Unable to save the new verification code. Please try again.'
        )

    #response to client
    return UpdatedCodeResponse(
        response='Check your email for your new Wim verification code.'
    )
