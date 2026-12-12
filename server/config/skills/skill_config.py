#Configuration file for the agent skills 
import pathlib

SKILLS_DIR = pathlib.Path(__file__).resolve().parent

"""Constructing paths to retrieve skills -> Triage AgentS"""
#parent path for the triage agents
TRIAGE_SKILL_FILE_PARENT = SKILLS_DIR

#Context Agent 
CONTEXT_SKILL_FILE = pathlib.Path('triage') / 'context.md'
CONTEXT_SKILL_FILE_PATH = TRIAGE_SKILL_FILE_PARENT / CONTEXT_SKILL_FILE

#Policy Agent
POLICY_SKILL_FILE = pathlib.Path('triage') / 'policy.md'
POLICY_SKILL_FILE_PATH = TRIAGE_SKILL_FILE_PARENT / POLICY_SKILL_FILE

#Ticket Agent
TICKET_SKILL_FILE = pathlib.Path('triage') / 'ticket.md'
TICKET_SKILL_FILE_PATH = TRIAGE_SKILL_FILE_PARENT / TICKET_SKILL_FILE

"""Constructing path to retrieve skills -> Reasoning Agent"""
#Email tools
REASONING_SKILL_PARENT_PATH = SKILLS_DIR / 'reasoning'
EMAIL_TOOLS_SKILL_FILE = pathlib.Path('tools') / 'email' / 'email_tools.md'
EMAIL_TOOLS_SKILL_FILE_PATH = REASONING_SKILL_PARENT_PATH / EMAIL_TOOLS_SKILL_FILE

#Instructions for each reasoning message type
REASONING_INSTRUCTIONS_PATH = REASONING_SKILL_PARENT_PATH / 'instructions'
REASONING_CONTEXT_SKILL_FILE_PATH = REASONING_INSTRUCTIONS_PATH / 'context.md'
REASONING_TICKET_SKILL_FILE_PATH = REASONING_INSTRUCTIONS_PATH / 'tickets.md'
REASONING_OBJECTIVE_SKILL_FILE_PATH = REASONING_INSTRUCTIONS_PATH / 'objective.md'

"""Helper functions -> handles specific tasks"""
#reads in content from skill file 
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
    except Exception as error:
        raise error

#loads and stores agent content at skill name
def store_agent_skill_content(agent_skills:list[pathlib.Path]) -> dict:
    #check if lst empty 
    if not agent_skills:
        raise ValueError('Provide at least one agent skill file.')

    skill_dict = {} #holds the skills 
    #loop through list -> store at skill name 
    for skill in agent_skills:
        skill_name = skill.stem #name of skill file 

        #reading skill content 
        try:
            skill_content = read_agent_skill(
                SKILL_FILE=skill
            )

            skill_dict[skill_name] = skill_content #setting content at skill name 
        except FileNotFoundError as error:
            raise error
        except ValueError as error:
            raise error
        except Exception as error:
            error

    return skill_dict #skill content returned 
