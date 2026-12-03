#File for the dependency/helper functions -> auth routes 
import string 
import random
from aiohttp import (
    ClientSession,
    ClientError
)
import hmac 
import hashlib
import uuid 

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
                raise 

            _ = await response.json() #reading data -> cleans socket
    except ClientSession as error:
        raise error 

#generates hash for the code 
def hash_code(private_key:uuid.UUID, 
              verification_code:str):
    hashed_digest = hmac.new(
        key=private_key.bytes,
        msg=verification_code.encode('utf-8'),
        digestmod=hashlib.sha256
    ).digest()

    return hashed_digest #returns hashed str 
