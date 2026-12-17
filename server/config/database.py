#File to configure the server databases 
from sqlalchemy.engine import make_url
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
from asyncio import Event, Queue
from uuid import UUID

"""Configuring the relational database -> Postgres"""
class RelationalDatabase:
    def __init__(self, 
                 uri:str):
        #engine to connect to uri string
        url = make_url(uri)
        if url.drivername == 'postgresql':
            url = url.set(drivername='postgresql+asyncpg')
        self.async_engine = create_async_engine(url=url)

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
    PENDING_EMAIL = 'pending_email'
    INTERVENTION = 'intervention'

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
            case CacheValueType.PENDING_EMAIL | CacheValueType.INTERVENTION:
                return int(timedelta(days=3).total_seconds())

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

    async def consume(self, cache_key:str):
        return await self.cache_db.getdel(cache_key)

    async def insert_once(self, key:str, value:str, value_type:CacheValueType) -> bool:
        return bool(await self.cache_db.set(key, value, ex=self.get_exp_time(value_type), nx=True))

    async def insert_unique_list_item(self, cache_key:str, item_key:str, value:str,
                                      value_type:CacheValueType) -> bool:
        # Write the deduplication key and list entry together.
        script = """
            if not redis.call('SET', KEYS[2], '1', 'EX', ARGV[2], 'NX') then return 0 end
            redis.call('RPUSH', KEYS[1], ARGV[1])
            redis.call('EXPIRE', KEYS[1], ARGV[2])
            return 1
        """
        return bool(await self.cache_db.eval(script, 2, cache_key, item_key, value, self.get_exp_time(value_type)))

    #appending an item -> Redis creates the list on the first push
    async def insert_list_item(self, cache_key:str, value:str, value_type:CacheValueType | None=None):
        if value_type is None:
            await self.cache_db.rpush(cache_key, value)
            return

        #pushing the item and setting the list expiration together
        async with self.cache_db.pipeline(transaction=True) as pipeline:
            pipeline.rpush(cache_key, value)
            pipeline.expire(cache_key, self.get_exp_time(value_type))
            await pipeline.execute()

    #retrieving the items in insertion order
    async def retrieve_list(self, cache_key:str):
        return await self.cache_db.lrange(cache_key, 0, -1)

    async def remove_list_item(self, cache_key:str, value:str):
        return await self.cache_db.lrem(cache_key, 1, value)

    #Closes connection 
    async def close_cache(self):
        try:
            await self.cache_db.aclose() #async closes cache 
        except RedisError as error:
            raise error

"""Configuring the event queue for agent interventions"""
class InterventionQueue:
    def __init__(self):
        #queue holds pending interventions -> event wakes the waiting consumer
        self.queue:Queue[dict[str, str | None]] = Queue()
        self.event = Event()

    #storing the intervention -> signals the waiting consumer
    async def insert(self, intervention:dict[str, str | None]):
        await self.queue.put(intervention)
        self.event.set()

    #waiting for an intervention -> clears the signal once the queue drains
    async def retrieve(self) -> dict[str, str | None]:
        while self.queue.empty():
            await self.event.wait()

        intervention = self.queue.get_nowait()
        self.queue.task_done() #the queue hands the item off to the consumer
        if self.queue.empty():
            self.event.clear()

        return intervention

#Registry -> creates a queue only when a user needs one
class InterventionQueues:
    def __init__(self):
        self.queues:dict[UUID, InterventionQueue] = {}

    #retrieving the queue for the user's UUID
    def get_queue(self, user_id:UUID) -> InterventionQueue:
        queue = self.queues.get(user_id)
        if queue is None:
            queue = InterventionQueue()
            self.queues[user_id] = queue

        return queue

"""Configuring the server's APIs"""
class APIWrapper:
    @classmethod
    def initialize_agent_mail(cls, api_key:str):
        client = AgentMail(
            api_key=api_key
        )

        return client #returns api client
