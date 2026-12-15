#File for the Gemini tool schemas for replying to email
from .progress_schema import PROGRESS_NAME_PARAMETER, PROGRESS_SUMMARY_PARAMETER

"""Tool declarations -> reply to an existing email thread"""
REPLY_TO_EMAIL_SCHEMA = {
    'type':'function',
    'name':'reply_to_email',
    'description':"Reply to the current thread from the user's connected inbox through EmailEngine.",
    'parameters':{
        'type':'object',
        'properties':{
            'progress_summary':PROGRESS_SUMMARY_PARAMETER,
            'progress_name':PROGRESS_NAME_PARAMETER,
            'reply_text':{
                'type':'string',
                'description':'The plain-text body of the reply.'
            }
        },
        'required':['reply_text']
    }
}

REPLY_TO_AGENTMAIL_EMAIL_SCHEMA = {
    'type':'function',
    'name':'reply_to_agentmail_email',
    'description':"Reply to the current thread from the agent's AgentMail inbox.",
    'parameters':{
        'type':'object',
        'properties':{
            'progress_summary':PROGRESS_SUMMARY_PARAMETER,
            'progress_name':PROGRESS_NAME_PARAMETER,
            'reply_text':{
                'type':'string',
                'description':'The plain-text body of the reply.'
            }
        },
        'required':['reply_text']
    }
}
