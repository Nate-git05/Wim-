#File for the Gemini tool schemas for reporting email completion
from .progress_schema import PROGRESS_NAME_PARAMETER, PROGRESS_SUMMARY_PARAMETER

"""Tool declarations -> report that a delegated goal has been reached"""
COMPLETE_EMAIL_SCHEMA = {
    'type':'function',
    'name':'complete_email',
    'description':'Report the completed goal of a delegated conversation on the connected EmailEngine inbox.',
    'parameters':{
        'type':'object',
        'properties':{
            'progress_summary':PROGRESS_SUMMARY_PARAMETER,
            'progress_name':PROGRESS_NAME_PARAMETER,
            'summary':{
                'type':'string',
                'description':'Briefly explain what was achieved and what in the conversation supports that outcome.'
            }
        },
        'required':['summary']
    }
}

COMPLETE_AGENTMAIL_EMAIL_SCHEMA = {
    'type':'function',
    'name':'complete_agentmail_email',
    'description':'Report the completed goal of a delegated conversation on the AgentMail inbox.',
    'parameters':{
        'type':'object',
        'properties':{
            'progress_summary':PROGRESS_SUMMARY_PARAMETER,
            'progress_name':PROGRESS_NAME_PARAMETER,
            'summary':{
                'type':'string',
                'description':'Briefly explain what was achieved and what in the conversation supports that outcome.'
            }
        },
        'required':['summary']
    }
}
