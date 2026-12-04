"""Request and response schemas for signup and username setup."""

from pydantic import (
    BaseModel,
    EmailStr,
    model_validator,
    field_validator
)
import re

class UserSignup(BaseModel):
    """Personal details required to start signup."""
    first_name:str
    last_name:str
    email:EmailStr

    @field_validator('first_name')
    @classmethod
    def firstname_check(cls,
                        name:str,
                        LENGTH:int=50) -> str:
        name = name.strip()
        if not name:
            raise ValueError('First name is required.')

        if len(name) > LENGTH:
            raise ValueError(f'First name must be at most {LENGTH} characters.')

        pattern = r'[^a-zA-Z]'
        if re.search(pattern, name):
            raise ValueError('First name must contain only letters.')

        if any(char.isspace() for char in name):
            raise ValueError('First name must not contain whitespace.')

        return name.title()

    @field_validator('last_name')
    @classmethod
    def lastname_check(cls,
                        name:str,
                        LENGTH:int=50) -> str:
        name = name.strip()
        if not name:
            raise ValueError('Last name is required.')

        if len(name) > LENGTH:
            raise ValueError(f'Last name must be at most {LENGTH} characters.')

        pattern = r'[^a-zA-Z]'
        if re.search(pattern, name):
            raise ValueError('Last name must contain only letters.')

        if any(char.isspace() for char in name):
            raise ValueError('Last name must not contain whitespace.')

        return name.title()

    @model_validator(mode='after')
    def signup_check(self):
        if not all([
            self.first_name, self.last_name,
            self.email
        ]):
            raise ValueError('All signup fields are required.')

        return self

class SignupResponse(BaseModel):
    """Signup confirmation and temporary verification token."""
    response:str
    exp_token:str

class UsernameSetup(BaseModel):
    """Username chosen during identity setup."""

    username:str

    @field_validator('username')
    @classmethod
    def username_check(cls,
                       name:str,
                       MIN_LENGTH:int=3,
                       MAX_LENGTH:int=10):
        name = name.strip()
        if not name:
            raise ValueError('Username is required.')

        if len(name) < MIN_LENGTH or len(name) > MAX_LENGTH:
            raise ValueError(f'Username must be between {MIN_LENGTH} and {MAX_LENGTH} characters long.')

        pattern = r"[a-zA-Z]"
        if not re.search(pattern, name):
            raise ValueError('Username must contain at least one letter (A–Z).')

        if any(char.isspace() for char in name):
            raise ValueError('Username must not contain whitespace.')

        return name

#Schema for response from username setup
class SetupResponse(BaseModel):
    response:str