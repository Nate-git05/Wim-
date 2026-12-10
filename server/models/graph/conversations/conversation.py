#File for the conversation node schema for neo4j
from neomodel.async_.node import AsyncStructuredNode
from neomodel import (
    UniqueIdProperty, 
    StringProperty,
    DateTimeProperty
)
from neomodel.async_.relationship_manager import (
    AsyncRelationshipFrom
)
from server.models.graph.channels.emails.email_channel import EmailChannel
from datetime import datetime 
from uuid import UUID

"""Schema defines the conversation between channels in graph"""
class Conversations(AsyncStructuredNode):
    #unique identifiers 
    uid:UUID = UniqueIdProperty(db_property='id')
    conversation_thread_id:UUID = UniqueIdProperty()

    #defining attributes of node 
    conversation_name:str = StringProperty()
    conversation_description:str = StringProperty()

    #audit attributes 
    started_at:datetime = DateTimeProperty(default_now=True)
    ended_at:datetime = DateTimeProperty(default_now=True)

    #relationships attributes 
    email_participant_1 = AsyncRelationshipFrom(EmailChannel, 'PARTICIPATES_IN')
    email_participant_2 = AsyncRelationshipFrom(EmailChannel, 'PARTICIPATES_IN')