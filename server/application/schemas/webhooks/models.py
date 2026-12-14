#File for the webhook schemas 
from pydantic import BaseModel

"""Schemas for the AgentMail webhooks"""
#Schema for email message -> >= 64 KiN
class EmailMessage(BaseModel):
    event_id:str | None = None
    from_:str | None = None
    organization_id:str | None = None
    inbox_id:str | None = None 
    message_id:str | None = None
    thread_id:str | None = None
    reply_to:str | None = None 
    to:list[str]| None = None 

    #email content 
    subject:str | None = None
    text:str | None = None 
    html:str | None = None
    extracted_text:str | None = None
    extracted_html:str | None = None 

#Schema for the duplicate message event 
class DuplicateMessageResponse(BaseModel):
    response:str

#Schema for EmailEngine webhook acknowledgments
class EmailEngineWebhookResponse(BaseModel):
    response:str
