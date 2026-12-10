#File for the neo4j schema for the email channel 
from neomodel.async_.node import AsyncStructuredNode
from neomodel import (
    UniqueIdProperty,
    StringProperty,
    DateTimeProperty,
    BooleanProperty
)
from neomodel.async_.relationship_manager import (
    AsyncRelationshipTo,
    AsyncRelationshipFrom
)
from server.models.graph.users.user_channel import Channels
from server.models.graph.conversations.conversation import Conversations
from uuid import UUID
from datetime import datetime

"""Defines the channel for the users email in graph"""
class EmailChannel(AsyncStructuredNode):
    #identifiers of the model 
    id:UUID = UniqueIdProperty()
    address_id:UUID = UniqueIdProperty()

    #properties of the model 
    email_address:str = StringProperty()
    validated:bool = BooleanProperty(default=False)

    #audit attributes 
    created_at:datetime = DateTimeProperty(default_now=True)
    validated_at:datetime = DateTimeProperty(default_now=True) #when the user comes on 

    #relationship attributes 
    user_channel = AsyncRelationshipFrom(Channels, relation_type='OWNS')
    email = AsyncRelationshipTo('EmailChannel', relation_type='COMMUNICATES')
    user_organization = AsyncRelationshipFrom(relation_type='APART_OF')

    #relationship for the conversations 
    converses = AsyncRelationshipTo(Conversations, 'PARTICIPATES_IN')