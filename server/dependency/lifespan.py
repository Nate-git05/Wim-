#File for the application lifespan -> loads application attributes 
from fastapi import FastAPI
from contextlib import asynccontextmanager
from server.config.configuration import (
    POSTGRES_URI
)
from server.config.database import (
    RelationalDatabase
)

"""Configuring the lifespan """
@asynccontextmanager
def lifespan(app:FastAPI):
    relational_database = RelationalDatabase(
        uri=POSTGRES_URI
    )
    app.state.relational_database = relational_database #setting the app state -> relational database