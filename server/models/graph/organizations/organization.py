#File for the schema for the organization 
from neomodel.async_.node import AsyncStructuredNode
from neomodel import (
    UniqueIdProperty,
    StringProperty,
    DateTimeProperty,
    BooleanProperty
)
from neomodel.async_.relationship_manager import (
    AsyncRelationshipTo
)
from server.models.graph.channels.emails.email_channel import EmailChannel
from datetime import datetime
from uuid import UUID

"""Defines the organzation within the graph"""
class Organization(AsyncStructuredNode):
    uid:UUID = UniqueIdProperty(db_property='id')

    #properties of the node 
    domain:str = StringProperty()
    domain_name:str = StringProperty()
    validated:bool = BooleanProperty(default=False)

    #audit attributes 
    created_at:datetime = DateTimeProperty(default_now=True)
    validated_at:datetime = DateTimeProperty(default_now=True)

    #relationship attributes -> CHANNELS 
    contacted_emails = AsyncRelationshipTo(EmailChannel, relation_type='COMMUNICATES')
    organization_emails = AsyncRelationshipTo(EmailChannel, relation_type='APART_OF')
