#File for the Gemini tool schema for requesting user confirmation
from .progress_schema import PROGRESS_NAME_PARAMETER, PROGRESS_SUMMARY_PARAMETER

"""Tool declaration -> ask the user for confirmation"""
INTERVENE_EMAIL_SCHEMA = {
    'type':'function',
    'name':'intervene_email',
    'description':'Ask the user to make a decision or provide information only they can supply. Ask the sender directly for any details they can clarify.',
    'parameters':{
        'type':'object',
        'properties':{
            'progress_summary':PROGRESS_SUMMARY_PARAMETER,
            'progress_name':PROGRESS_NAME_PARAMETER,
            'summary':{
                'type':'string',
                'description':'A brief summary of the email conversation so far.'
            },
            'confirmation_question':{
                'type':'string',
                'description':'The specific question the user needs to answer before the agent continues.'
            }
        },
        'required':['summary', 'confirmation_question']
    }
}
