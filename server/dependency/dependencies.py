#File for the application dependency getters
from fastapi.requests import Request
from server.config.database import (
    RelationalDatabase
)

"""Configuring the Wim's dependency getters"""
#database dependencies 
async def get_relational_database(request:Request):
    try:
        relational_database:RelationalDatabase = request.app.state.relational_database

        async with relational_database.async_session() as session:
            yield session #returns generator -> depends handles 
    except Exception as error:
        raise error 
    
def get_cache_db(request:Request):
    return request.app.state.cache_db