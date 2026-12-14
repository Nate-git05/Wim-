#File for the enums used by the home inbox
from enum import StrEnum

#states for an inbox message
class InboxMessageState(StrEnum):
    UNREAD='UNREAD'
    READ='READ'

#types of messages shown in the user's inbox
class InboxMessageType(StrEnum):
    INTERVENTION='INTERVENTION'
    PENDING_TICKET='PENDING_TICKET'
    OBJECTIVE_COMPLETED='OBJECTIVE_COMPLETED'
    TICKET_COMPLETED='TICKET_COMPLETED'
