#File to configure the server databases 
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    create_async_engine,
    async_sessionmaker
)
from redis.asyncio import (
    Redis, 
    RedisError
)
from enum import StrEnum
from datetime import timedelta
from agentmail import AgentMail

"""Configuring the relational database -> Postgres"""
class RelationalDatabase:
    def __init__(self, 
                 uri:str):
        #engine to connect to uri string
        self.async_engine = create_async_engine(
            url=uri
        )

        #binds engine to the session maker
        self.async_session = async_sessionmaker(
            bind=self.async_engine,
            class_=AsyncSession,
            expire_on_commit=False, 
            autoflush=False
        )

    #method -> closes engine connection to uri 
    async def dispose_engine(self):
        try:
            await self.async_engine.dispose()
        except Exception as error:
            raise error

"""Configuring the cache database -> Redis"""
#Enum for the cache types 
class CacheValueType(StrEnum):
    VERIFICATION = 'verification'
    WEBHOOK_EVENT = 'webhook_event'

#Wrapper for the cache database 
class CacheDatabase:
    def __init__(self, 
                 redis_host:str, 
                 port:int, 
                 decoded_responses:bool=True):
        self.cache_db = Redis(
            host=redis_host,
            port=port,
            decode_responses=decoded_responses
        )

    @staticmethod
    def get_exp_time(value_type:CacheValueType):
        match value_type:
            case CacheValueType.VERIFICATION:
                duration = timedelta(minutes=10)
                return int(duration.total_seconds()) #returns 10 minutes in seconds 
            case CacheValueType.WEBHOOK_EVENT:
                return int(timedelta(hours=48).total_seconds())

    #CRUD methods 
    #Create 
    async def insert(self, key:str, value:str,value_type):
        exp_time = self.get_exp_time(value_type) #exp time for cache 

        try:
            #inserting value into cache 
            await self.cache_db.set(name=key,
                                    value=value, 
                                    ex=exp_time)
        except RedisError as error:
            raise error

    #Retrieve
    async def retrieve(self, cache_key:str):
        #retriveing value from key
        try:
            cache_value = await self.cache_db.get(
                name=cache_key
            )

            return cache_value #returns value from cache 
        except RedisError as error:
            raise error

    #Closes connection 
    async def close_cache(self):
        try:
            await self.cache_db.aclose() #async closes cache 
        except RedisError as error:
            raise error

"""Configuring the server's APIs"""
class APIWrapper:
    @classmethod
    def initialize_agent_mail(cls, api_key:str):
        client = AgentMail(
            api_key=api_key
        )

        return client #returns api client
