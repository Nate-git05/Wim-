#File for the Gemini tool schema for requesting user confirmation
from .progress_schema import PROGRESS_NAME_PARAMETER, PROGRESS_SUMMARY_PARAMETER

"""Tool declaration -> queue a question for the user in Wim"""
INTERVENE_EMAIL_SCHEMA = {
    'type':'function',
    'name':'intervene_email',
    'description':'Ask the user in Wim for a decision or missing information before continuing the email conversation.',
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
