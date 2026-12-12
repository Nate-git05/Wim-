#File for the Gemini tool schema for requesting user confirmation
"""Tool declaration -> queue a question for the user in Wim"""
INTERVENE_EMAIL_SCHEMA = {
    'type':'function',
    'name':'intervene_email',
    'description':'Ask the user in Wim for a decision or missing information before continuing the email conversation.',
    'parameters':{
        'type':'object',
        'properties':{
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
