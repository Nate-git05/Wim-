#File for the helper functions used by the agent tools
from aiohttp import (
    ClientSession,
    ClientError
)
from urllib.parse import quote

"""Helper functions -> sends plain text emails for the agent"""
#sends email
async def send_email(base_url:str,
                     account_id:str,
                     access_token:str,
                     text:str,
                     http_client:ClientSession,
                     to:list[dict[str, str]] | None=None,
                     subject:str | None=None,
                     reply_to_message_id:str | None=None,
                     message_id:str | None=None):
    #configuring the EmailEngine account and API token
    url = f"{base_url.rstrip('/')}/v1/account/{quote(account_id, safe='')}/submit"
    headers = {'Authorization':f'Bearer {access_token}'}

    #building the text email payload
    data:dict[str, str | list[dict[str, str]] | dict[str, str]] = {'text':text}
    if reply_to_message_id:
        #EmailEngine derives the recipients and threading headers from this message
        data['reference'] = {
            'message':reply_to_message_id,
            'action':'reply'
        }
    else:
        if not to:
            raise ValueError('A recipient is required to start an email.')
        data['to'] = to
        if message_id:
            data['messageId'] = message_id
        if subject is not None:
            data['subject'] = subject

    #request made to send email -> provider API
    async with http_client.post(
        url=url,
        headers=headers,
        json=data
    ) as response:
        #checking status of response
        if response.status < 200 or response.status >= 300:
            raise ClientError('Unable to send the agent email.')

        return await response.json() #returns the queued delivery response
