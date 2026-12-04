"""Schemas for the verification routes."""

from pydantic import BaseModel, field_validator

#Schema for the user verification code 
class UserVerification(BaseModel):
    user_code:str

    #validating entered field 
    @field_validator('user_code')
    @classmethod
    def code_check(cls, 
                   code:str,
                   LENGTH:int=6) -> str:
        code = code.strip() #stripping leading/ending whitespace 
        if not code:
            raise ValueError('Verification code is required.')

        #check code length 
        if len(code) != LENGTH:
            raise ValueError(f'Verification code must be {LENGTH} digits long.')

        #ensuring the code is only digits 
        if not code.isdigit():
            raise ValueError('Verification code must contain only digits.')

        return code #returns code 

#Schema for verification response 
class VerificationResponse(BaseModel):
    token:str
    response:str

#Schema for the response for the 
class UpdatedCodeResponse(BaseModel):
    response:str
