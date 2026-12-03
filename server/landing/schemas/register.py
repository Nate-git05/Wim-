#Schema file for the user Wim registration 
from pydantic import (
    BaseModel, 
    EmailStr,
    model_validator,
    field_validator
)
from pydantic_extra_types.phone_numbers import PhoneNumber
import re 

#Schema for the user registration 
class UserRegistration(BaseModel):
    #personal/contact attributes 
    first_name:str
    last_name:str
    email:EmailStr
    phonenumber:PhoneNumber

    #validating field attributes 
    @field_validator('first_name')
    @classmethod
    def firstname_check(cls, 
                        name:str,
                        LENGTH:int=50) -> str:
        name = name.strip() #stripping leading/ending whitespace 
        if not name:
            raise ValueError('First name cannot be empty.')

        #ensuring first name length doesn't exceed max length
        if len(name) > LENGTH:
            raise ValueError(f'First name must be {LENGTH} characters or fewer.')

        return name.title()  

    #validating field attributes 
    @field_validator('last_name')
    @classmethod
    def firstname_check(cls, 
                        name:str,
                        LENGTH:int=50) -> str:
        name = name.strip() #stripping leading/ending whitespace 
        if not name:
            raise ValueError('Last name cannot be empty.')

        #ensuring last name length doesn't exceed max length
        if len(name) > LENGTH:
            raise ValueError(f'First name must be {LENGTH} characters or fewer.')

        return name.title() 

#Schema for the registration response 
class RegistrationResponse(BaseModel):
    response:str