#Configuration file for the agent skills 
import pathlib

"""Constructing paths for the skills files"""
#Context agent skill path 
SKILL_FILE = pathlib.Path('application') / 'agent' / 'skills/context/context.md'
SKILL_FILE_PARENT = pathlib.Path(__file__).resolve().parent.parent
CONTEXT_SKILL_FILE_PATH = SKILL_FILE_PARENT / SKILL_FILE

#Reasoning agent skill paths

"""Helper function-> retrieves the skill content from file"""
def read_agent_skill(SKILL_FILE:pathlib.Path): 
    #check if file exists 
    if not SKILL_FILE.is_file():
        raise FileNotFoundError(f'Agent skill file not found: {SKILL_FILE}')
    
    #reading skill from file
    try:
        with open(
            file=SKILL_FILE,
            mode='r',
            encoding='utf-8'
        ) as file:
            skill_content = file.read() #reads file -> returns string 

            #check if no content 
            if not skill_content:
                raise ValueError(f'Agent skill file is empty: {SKILL_FILE}')

            return skill_content #returns agent skill
    except ValueError as error:
        raise error
