TIME_FIELDS = {
    'start':{'type':'string', 'description':'Proposed start as ISO 8601 with an explicit time zone offset.'},
    'end':{'type':'string', 'description':'Proposed end as ISO 8601 with an explicit time zone offset.'}
}

CHECK_CALENDAR_AVAILABILITY_SCHEMA = {
    'type':'function',
    'name':'check_calendar_availability',
    'description':'Check whether the owner’s primary Google Calendar is free for one proposed time. Returns availability without event details.',
    'parameters':{'type':'object', 'properties':TIME_FIELDS, 'required':['start', 'end']}
}

BOOK_CALENDAR_EVENT_SCHEMA = {
    'type':'function',
    'name':'book_calendar_event',
    'description':'Reserve a mutually agreed, authorized meeting on the owner’s primary calendar. Rechecks for conflicts. Confirm by email after booking succeeds.',
    'parameters':{
        'type':'object',
        'properties':{**TIME_FIELDS, 'title':{'type':'string', 'description':'Short, non-sensitive calendar event title.'}},
        'required':['start', 'end', 'title']
    }
}
