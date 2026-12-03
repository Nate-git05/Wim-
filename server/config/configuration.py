#Configuration file for the server -> handles API, dependency configs
import yaml
import pathlib
from sqlalchemy.orm import DeclarativeBase

"""Configuring the path for the YAML files"""
try:
    YAML_FILE = pathlib.Path('yaml_files') / 'dev.yaml' #path for the yaml file 
    PARENT_PATH = pathlib.Path(__file__).resolve().parent
    YAML_FILE_PATH = PARENT_PATH / YAML_FILE #path for the yaml file 
except TypeError as error:
    raise error 

#check if the file exists 
if not YAML_FILE_PATH.is_file():
    raise ValueError('')

#Reading the file -> loading in the YAML file 
try:
    with open(YAML_FILE_PATH, 
              mode='r',
              encoding='utf-8') as yaml_file:
        file_content = yaml.safe_load(yaml_file) #loads in the yaml file 

        #checking if yaml loads in as dict 
        if not isinstance(file_content, dict):
            raise Exception(
                f"Expected YAML file to load as a dict, but got {type(file_content).__name__}."
            )
except Exception as error:
    raise error

"""Configuring the server\'s databases"""
#relational -> Postgres
class Base(DeclarativeBase):
    pass

POSTGRES_URI = file_content.get('postgres_uri') #retrieving uri str from file 
if not POSTGRES_URI:
    raise ValueError('')

#cache -> Redis 
REDIS_HOST = file_content.get('redis_host')
PORT = file_content.get('redis_port')
if not all([REDIS_HOST, PORT]):
    raise ValueError('')



