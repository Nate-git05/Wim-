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
    AsyncRelationshipFrom,
    AsyncRelationship
)
from uuid import UUID
from datetime import datetime

"""Defines the channel for the users email in graph"""
class EmailChannel(AsyncStructuredNode):
    #identifiers of the model 
    uid:UUID = UniqueIdProperty(db_property='id')
    address_id:UUID = UniqueIdProperty()

    #properties of the model 
    email_address:str = StringProperty()
    validated:bool = BooleanProperty(default=False)

    #audit attributes 
    created_at:datetime = DateTimeProperty(default_now=True)
    validated_at:datetime = DateTimeProperty(default_now=True) #when the user comes on 

    #relationship attributes 
    user_channel = AsyncRelationshipFrom('server.models.graph.users.user_channel.Channels', relation_type='OWNS')
    email_contact = AsyncRelationship('EmailChannel', relation_type='COMMUNICATES') #email it comminicates with
    user_organization = AsyncRelationshipFrom('server.models.graph.organizations.organization.Organization', relation_type='APART_OF')

    #relationship for the conversations 
    converses = AsyncRelationshipTo('server.models.graph.conversations.conversation.Conversations', 'PARTICIPATES_IN')