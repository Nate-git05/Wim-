#File to configure the server databases 
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    create_async_engine,
    async_sessionmaker
)
from typing import AsyncGenerator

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