#File for the login schemas for the user 
from pydantic import (
    BaseModel,
    EmailStr,
    model_validator
)

"""Schemas for the login"""
#Schema for the user login 
class UserLogin(BaseModel):
    username:str
    email:EmailStr

    #validating schema model 
    @model_validator(mode='after')
    def login_check(self):
        if not all([
            self.username,
            self.email
        ]):
            raise ValueError('Username and email are required.')

        return self #returns schema

#Schema for the login response 
class LoginResponse(BaseModel):
    exp_token:str 
    response:str


"""Schema for logout schemas"""
class LogOutResponse(BaseModel):
    response:str
