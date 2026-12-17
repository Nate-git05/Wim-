#Configuration file for the server -> handles API, dependency configs
import yaml
import pathlib
import os
import re
from server.models.relational.base import Base
from neomodel import config, get_config

"""Configuring the path for the YAML files"""
#Server config 
try:
    environment = os.environ.get('WIM_ENV', 'dev')
    if environment not in ('dev', 'prod'):
        raise ValueError('WIM_ENV must be dev or prod.')
    YAML_FILE = pathlib.Path('yaml_files') / f'{environment}.yaml'
    PARENT_PATH = pathlib.Path(__file__).resolve().parent
    YAML_FILE_PATH = PARENT_PATH / YAML_FILE #path for the yaml file
    local_dev_config = YAML_FILE_PATH.with_name('dev.local.yaml')
    if environment == 'dev' and local_dev_config.is_file():
        YAML_FILE_PATH = local_dev_config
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
    raise FileNotFoundError(f'Server configuration file not found: {YAML_FILE_PATH}')
if not EMAIL_YAML_FILE_PATH.is_file():
    raise FileNotFoundError(f'Email template configuration file not found: {EMAIL_YAML_FILE_PATH}')

"""Reading the information from YAML files"""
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

#resolving environment references without storing credentials in YAML
missing_variables = []
for key, value in file_content.items():
    if key == 'agent_mail_access_token' and all(
        os.environ.get(variable)
        for variable in ('WIM_AGENT_MAIL_RECEIVED_WEBHOOK_SECRET', 'WIM_AGENT_MAIL_EVENTS_WEBHOOK_SECRET')
    ):
        continue
    reference = re.fullmatch(r'\$\{([A-Z][A-Z0-9_]*)\}', value) if isinstance(value, str) else None
    if reference:
        variable = reference.group(1)
        value = os.environ.get(variable)
        if not value:
            missing_variables.append(variable)
        file_content[key] = value

if missing_variables:
    raise ValueError(f'Missing Wim environment variables: {", ".join(missing_variables)}')

for key in ('redis_port', 'max_pool_size'):
    if file_content.get(key) is not None:
        file_content[key] = int(file_content[key])

#Reading email config file -> YAML data loaded as dict 
try:
    with open(EMAIL_YAML_FILE_PATH,
              mode='r',
              encoding='utf-8') as file:
        email_file_config = yaml.safe_load(file) #loading in yaml data 

        #check if file type == dict 
        if not isinstance(email_file_config, dict):
            raise ValueError(
                f"Expected YAML file to load as a dict, but got {type(email_file_config).__name__}."
            )
except ValueError as error:
    raise error

"""Configuring server's personal attributes"""
PRIVATE_KEY = file_content.get('private_key')
EMAIL_ENGINE_ID = file_content.get('email_engine_id')
EMAIL_ENGINE_URL = file_content.get('email_engine_url')
EMAIL_ENGINE_ACCESS_TOKEN = file_content.get('email_engine_access_token')
DOMAIN_NAME = file_content.get('default_domain')
EMAIL_ENGINE_PRIVATE_KEY = file_content.get('email_engine_private_key')
if not all([
    PRIVATE_KEY, EMAIL_ENGINE_ID,
    EMAIL_ENGINE_ACCESS_TOKEN, DOMAIN_NAME,
    EMAIL_ENGINE_PRIVATE_KEY
]):
    raise ValueError('Server configuration requires private_key, email_engine_id, email_engine_access_token, and default_domain.')

"""Server\'s email configuration"""
EMAIL_TEXT_CONFIG = email_file_config.get('email_text')
EMAIL_HTML_CONFIG = email_file_config.get('email_html')
if not all([
    EMAIL_TEXT_CONFIG, EMAIL_HTML_CONFIG
]):
    raise ValueError('Email template configuration requires email_text and email_html.')

"""Configuring the server\'s databases"""
#relational -> Postgres
POSTGRES_URI = file_content.get('postgres_uri') #retrieving uri str from file 
if not POSTGRES_URI:
    raise ValueError('PostgreSQL configuration requires postgres_uri.')

#cache -> Redis 
REDIS_HOST = file_content.get('redis_host')
PORT = file_content.get('redis_port')
if not all([REDIS_HOST, PORT]):
    raise ValueError('Redis configuration requires redis_host and redis_port.')

#graph -> Neo4j
NEO4J_URI = file_content.get('neo4j_uri')
MAX_CONNECTIONS_POOL_SIZE = file_content.get('max_pool_size')
if not all([NEO4J_URI,
            MAX_CONNECTIONS_POOL_SIZE]):
    raise ValueError('Neo4j configuration requires neo4j_uri and max_pool_size.')

#document -> MongoDB database
MONGO_DB_URI = file_content.get('mongodb_uri')
if not MONGO_DB_URI:
    raise ValueError('MongoDB configuration requires mongodb_uri.')

"""Configuring the server\'s API"""
#AgentMail API
AGENT_MAIL_API_KEY = os.environ.get('WIM_AGENT_MAIL_API_KEY') or file_content.get('agent_mail_api_key')
AGENT_MAIL_ACCESS_TOKEN = file_content.get('agent_mail_access_token')
AGENT_MAIL_RECEIVED_WEBHOOK_SECRET = os.environ.get('WIM_AGENT_MAIL_RECEIVED_WEBHOOK_SECRET') or AGENT_MAIL_ACCESS_TOKEN
AGENT_MAIL_EVENTS_WEBHOOK_SECRET = os.environ.get('WIM_AGENT_MAIL_EVENTS_WEBHOOK_SECRET') or AGENT_MAIL_ACCESS_TOKEN
if not all([
    AGENT_MAIL_API_KEY,
    AGENT_MAIL_RECEIVED_WEBHOOK_SECRET,
    AGENT_MAIL_EVENTS_WEBHOOK_SECRET
]):
    raise ValueError('AgentMail configuration requires an API key and webhook signing secrets.')

"""Configuring the server\'s AI Apis"""
#OpenAI API -> Context Agent 
OPENAI_API_KEY = file_content.get('openai_api_key')
CONTEXT_AGENT_MODEL = file_content.get('context_model_name')
if not all([
    OPENAI_API_KEY,
    CONTEXT_AGENT_MODEL
]):
    raise ValueError('OpenAI configuration requires openai_api_key and context_model_name.')

#Google Gemini API -> Reasoning Agent
GOOGLE_GEMINI_API_KEY = file_content.get('google_gemini_api_key')
REASONING_AGENT_MODEL = file_content.get('reasoning_model_name')
if not all([
    GOOGLE_GEMINI_API_KEY,
    REASONING_AGENT_MODEL
]):
    raise ValueError('Google Gemini configuration requires google_gemini_api_key and reasoning_model_name.')
