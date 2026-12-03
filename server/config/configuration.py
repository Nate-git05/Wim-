#Configuration file for the server -> handles API, dependency configs
import yaml
import pathlib
from sqlalchemy.orm import DeclarativeBase

"""Configuring the path for the YAML files"""
#Server config 
try:
    YAML_FILE = pathlib.Path('yaml_files') / 'dev.yaml' #path for the yaml file 
    PARENT_PATH = pathlib.Path(__file__).resolve().parent
    YAML_FILE_PATH = PARENT_PATH / YAML_FILE #path for the yaml file 
except TypeError as error:
    raise error 

#email configuration YAML file 
try:
    EMAIL_YAML_FILE = pathlib.Path('yaml_files') / 'email' / 'email_config.yaml'
    EMAIL_YAML_FILE_PATH = PARENT_PATH / EMAIL_YAML_FILE #path to the YAML file 
except TypeError as error:
    raise error 

#check if the file exists 
if not YAML_FILE_PATH.is_file():
    raise FileNotFoundError('')
if not EMAIL_YAML_FILE_PATH.is_file():
    raise FileNotFoundError('')

#Reading the server config file -> loading in the YAML file 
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

#Reading email config file -> YAML data loaded as dict 
try:
    with open(EMAIL_YAML_FILE_PATH,
              mode='r',
              encoding='utf-8') as file:
        email_file_config = yaml.safe_load(file) #loading in yaml data 

        #check if file type == dict 
        if not isinstance(email_file_config, dict):
            raise Exception(
                f"Expected YAML file to load as a dict, but got {type(email_file_config).__name__}."
            )
except Exception as error:
    raise error


"""Configuring server's personal attributes"""
PRIVATE_KEY = file_content.get('private_key')
EMAIL_ENGINE_ID = file_content.get('email_engine_id')
EMAIL_ENGINE_ACCESS_TOKEN = file_content.get('email_engine_access_token')
if not all([
    PRIVATE_KEY, EMAIL_ENGINE_ID,
    EMAIL_ENGINE_ACCESS_TOKEN
]):
    raise ValueError('')

"""Server\'s email configuration"""
EMAIL_TEXT_CONFIG = email_file_config.get('email_text')
EMAIL_HTML_CONFIG = email_file_config.get('email_html')
if not all([
    EMAIL_TEXT_CONFIG, EMAIL_HTML_CONFIG
]):
    raise ValueError('')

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





