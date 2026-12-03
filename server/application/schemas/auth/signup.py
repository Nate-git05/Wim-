#File for the Wim signup schemas 
from pydantic import (
    BaseModel,
    EmailStr,
    model_validator, 
    field_validator
)
import re 

"""Schemas for the signup route"""
#Schema for the user signup 
class UserSignup(BaseModel):
    first_name:str
    last_name:str
    email:EmailStr

    #validating the fields 
    @field_validator('first_name')
    @classmethod
    def firstname_check(cls, 
                        name:str,
                        LENGTH:int=50) -> str:
        name = name.strip() #removes leading/ending whitespace 
        if not name:
            raise ValueError('First name is required.')

        if len(name) > LENGTH:
            raise ValueError(f'First name must be at most {LENGTH} characters.')

        #checking str pattern 
        pattern = r'[^a-zA-Z]'
        if re.search(pattern, name):
            raise ValueError('First name must contain only letters.')
        
        return name.title() #returns str title-cased 

    @field_validator('last_name')
    @classmethod
    def lastname_check(cls, 
                        name:str,
                        LENGTH:int=50) -> str:
        name = name.strip() #removes leading/ending whitespace 
        if not name:
            raise ValueError('Last name is required.')

        if len(name) > LENGTH:
            raise ValueError(f'Last name must be at most {LENGTH} characters.')

        #checking str pattern 
        pattern = r'[^a-zA-Z]'
        if re.search(pattern, name):
            raise ValueError('Last name must contain only letters.')

        return name.title() #returns str title-cased 

    #validating schema model 
    @model_validator(mode='after')
    def signup_check(self):
        if not all([
            self.first_name, self.last_name,
            self.email
        ]):
            raise ValueError('All signup fields are required.')

        return self #returns model schema 

#Schema for the response -> signup
class SignupResponse(BaseModel):
    response:str
    exp_token:str

"""Schemas for the verify route"""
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
            raise ValueError(ValueError('Verification code is required.'))

        #check code length 
        if len(code) != LENGTH:
            raise ValueError(ValueError(f'Verification code must be {LENGTH} digits long.'))

        #ensuring the code is only digits 
        if not code.isdigit():
            raise ValueError(ValueError('Verification code must contain only digits.'))

        return code #returns code 

#Schema for verification response 
class VerificationResponse(BaseModel):
    token:str
    response:str

#Schema for the response for the 
class UpdatedCodeResponse(BaseModel):
    response:str