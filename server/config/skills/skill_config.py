#Configuration file for the agent skills 
import pathlib

"""Constructing paths for the skills files"""
#Context agent skill path 
SKILL_FILE = pathlib.Path('application') / 'agent' / 'skills/context/context.md'
SKILL_FILE_PARENT = pathlib.Path(__file__).resolve().parent.parent
CONTEXT_SKILL_FILE_PATH = SKILL_FILE_PARENT / SKILL_FILE

#Reasoning agent skill paths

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
        raise ValueError('')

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