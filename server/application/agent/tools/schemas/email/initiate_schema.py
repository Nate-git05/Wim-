#File for the Gemini tool schemas for starting an email
from .progress_schema import PROGRESS_NAME_PARAMETER, PROGRESS_SUMMARY_PARAMETER

"""Tool declarations -> start a new thread for the delegated objective"""
INITIATE_EMAIL_SCHEMA = {
    'type':'function',
    'name':'initiate_email',
    'description':"Start a new email to the objective's recipient from the user's connected inbox through EmailEngine.",
    'parameters':{
        'type':'object',
        'properties':{
            'progress_summary':PROGRESS_SUMMARY_PARAMETER,
            'progress_name':PROGRESS_NAME_PARAMETER,
            'subject':{
                'type':'string',
                'description':'The subject of the new email.'
            },
            'email_text':{
                'type':'string',
                'description':'The plain-text body of the new email.'
            }
        },
        'required':['subject', 'email_text']
    }
}

INITIATE_AGENTMAIL_EMAIL_SCHEMA = {
    'type':'function',
    'name':'initiate_agentmail_email',
    'description':"Start a new email to the objective's recipient from the agent's AgentMail inbox.",
    'parameters':{
        'type':'object',
        'properties':{
            'progress_summary':PROGRESS_SUMMARY_PARAMETER,
            'progress_name':PROGRESS_NAME_PARAMETER,
            'subject':{
                'type':'string',
                'description':'The subject of the new email.'
            },
            'email_text':{
                'type':'string',
                'description':'The plain-text body of the new email.'
            }
        },
        'required':['subject', 'email_text']
    }
}
