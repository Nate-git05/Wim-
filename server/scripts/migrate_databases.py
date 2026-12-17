"""Apply the PostgreSQL, Neo4j, and MongoDB schemas without starting Wim."""
import argparse
import asyncio
import importlib
import os
import pkgutil
from pathlib import Path

import yaml
from neomodel import adb
from pymongo import AsyncMongoClient
from pymongo.errors import OperationFailure
from sqlalchemy import inspect
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.schema import CreateIndex

SERVER_DIR = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = SERVER_DIR / 'models' / 'relational' / 'migrations'


async def migrate_postgres(uri:str):
    from server.models.relational.base import Base
    from server.models import relational

    for module in pkgutil.walk_packages(relational.__path__, prefix=f'{relational.__name__}.'):
        importlib.import_module(module.name)

    url = make_url(uri)
    if url.drivername == 'postgresql':
        url = url.set(drivername='postgresql+asyncpg')
    engine = create_async_engine(url, connect_args={'timeout':10})
    try:
        async with engine.begin() as connection:
            await connection.exec_driver_sql("SELECT pg_advisory_xact_lock(hashtext('wim-schema-migration'))")
            await connection.run_sync(Base.metadata.create_all)
            await connection.exec_driver_sql((MIGRATIONS_DIR / 'fix_verification_schema.sql').read_text())
            await connection.exec_driver_sql((MIGRATIONS_DIR / 'add_delegation_columns.sql').read_text())
            await connection.exec_driver_sql((MIGRATIONS_DIR / 'fix_ticket_mailbox_foreign_keys.sql').read_text())
            await connection.exec_driver_sql((MIGRATIONS_DIR / 'allow_emailengine_managed_tokens.sql').read_text())
            await connection.exec_driver_sql((MIGRATIONS_DIR / 'allow_pending_usernames.sql').read_text())

            def verify_schema(sync_connection):
                inspector = inspect(sync_connection)
                for table in Base.metadata.sorted_tables:
                    columns = {column['name'] for column in inspector.get_columns(table.name)}
                    missing = set(table.columns.keys()) - columns
                    if missing:
                        raise RuntimeError(f'{table.name} is missing columns: {", ".join(sorted(missing))}')
                    for index in table.indexes:
                        sync_connection.execute(CreateIndex(index, if_not_exists=True))

            await connection.run_sync(verify_schema)
    finally:
        await engine.dispose()


async def migrate_neo4j(uri:str):
    from server.models.graph.channels.emails.email_channel import EmailChannel
    from server.models.graph.conversations.conversation import Conversations
    from server.models.graph.organizations.organization import Organization
    from server.models.graph.users.user_channel import Channels

    await adb.set_connection(url=uri)
    try:
        await adb.cypher_query('RETURN 1')
        for model in (EmailChannel, Conversations, Organization, Channels):
            await adb.install_labels(model)
    finally:
        await adb.close_connection()


async def migrate_mongodb(uri:str):
    from server.models.document.schema import DOCUMENT_MODELS, initialize_document_models

    async with AsyncMongoClient(uri, uuidRepresentation='standard', serverSelectionTimeoutMS=10000) as client:
        database = client.get_default_database(default='wim')
        existing = set(await database.list_collection_names())
        for model in DOCUMENT_MODELS:
            name = model.Settings.name
            if name not in existing:
                try:
                    await database.create_collection(name, check_exists=False)
                except OperationFailure as error:
                    if error.code != 48: #another process already created the collection
                        raise
        await initialize_document_models(database)


def resolve_connection(settings:dict, key:str, override:str) -> str | None:
    value = os.environ.get(override) or settings.get(key)
    if isinstance(value, str) and value.startswith('${') and value.endswith('}'):
        return os.environ.get(value[2:-1])
    return value


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', choices=('all', 'postgres', 'neo4j', 'mongodb'), default='all')
    args = parser.parse_args()
    if os.getenv('WIM_ENV', 'dev') != 'dev':
        parser.error('This command is configured to migrate the dev environment.')

    settings = yaml.safe_load((SERVER_DIR / 'config' / 'yaml_files' / 'dev.yaml').read_text())
    databases = {
        'postgres':('postgres_uri', 'WIM_MIGRATION_POSTGRES_URI', migrate_postgres),
        'neo4j':('neo4j_uri', 'WIM_MIGRATION_NEO4J_URI', migrate_neo4j),
        'mongodb':('mongodb_uri', 'WIM_MIGRATION_MONGODB_URI', migrate_mongodb)
    }
    failures = []
    for name, (key, override, migrate) in databases.items():
        if args.database not in ('all', name):
            continue
        uri = resolve_connection(settings, key, override)
        if not uri:
            failures.append(name)
            print(f'{name}: database URI is missing.')
            continue
        try:
            async with asyncio.timeout(120):
                await migrate(uri)
        except Exception as error:
            failures.append(name)
            driver_code = getattr(error, 'sqlstate', None) or getattr(error, 'code', None)
            print(f'{name}: migration failed ({type(error).__name__}'
                  f'{f", {driver_code}" if driver_code else ""}).')
        else:
            print(f'{name}: migration complete.')

    return 1 if failures else 0


if __name__ == '__main__':
    raise SystemExit(asyncio.run(main()))
