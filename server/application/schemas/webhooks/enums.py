#File for the webhooks str enums 
from enum import StrEnum

#Enums for the Webhook Events 
class WebhookEvents(StrEnum):
    RECIEVED='message.recieved'
    DELIVERED='message.delivered'
    REJECTED='message.rejected'

#Enums for message recieved types 
class MessageRecievedTypes(StrEnum):
    RECIEVED='message.received'
    RECIEVED_SPAM='message.received.spam'
    RECIEVED_BLOCKED='message.received.blocked'
    RECIEVED_UNAUTHENTICATED='message.received.unauthenticated'