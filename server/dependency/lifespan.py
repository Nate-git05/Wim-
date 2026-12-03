#File for the application lifespan -> loads application attributes 
from fastapi import FastAPI
from contextlib import asynccontextmanager
from server.config.configuration import (
    POSTGRES_URI,
    REDIS_HOST, 
    PORT
)
from server.config.database import (
    RelationalDatabase, 
    CacheDatabase
)

"""Configuring the lifespan """
@asynccontextmanager
def lifespan(app:FastAPI):
    #Configuring the databases 
    relational_database = RelationalDatabase(
        uri=POSTGRES_URI
    )
    app.state.relational_database = relational_database #setting the app state -> relational database

    cache_database = CacheDatabase(
        redis_host=REDIS_HOST,
        port=PORT
    )
    app.state.cache_db = cache_database
