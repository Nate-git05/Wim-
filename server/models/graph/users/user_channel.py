#File for the Neo4j model for the users channel 
from neomodel.async_.node import AsyncStructuredNode
from neomodel import (
    UniqueIdProperty,
    StringProperty,
    DateTimeProperty
)
from neomodel.async_.relationship_manager import (
    AsyncRelationshipTo
)
from server.models.graph.channels.emails.email_channel import EmailChannel
from uuid import UUID
from datetime import datetime

"""Schema defines the representation of the user's communication channels"""
class Channels(AsyncStructuredNode):
    #unique identifiers 
    id:UUID = UniqueIdProperty() #random uuid for 
    user_id:UUID = UniqueIdProperty()

    #personal attributes 
    name:str = StringProperty()

    #audit attributes 
    created_at:datetime = DateTimeProperty(default_now=True)
    updated_at:datetime = DateTimeProperty(default_now=True)

    #relationship attributes -> communication outlets 
    email:str = AsyncRelationshipTo(EmailChannel, relation_type='OWNS')