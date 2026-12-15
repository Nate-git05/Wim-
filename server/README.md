# Wim server

Wim gives users an AI representative that can initiate and handle email conversations within the permissions they set. Users can connect a mailbox or use their dedicated AgentMail address. They can assign an Objective or delegate an existing conversation through a pending Ticket.

## Run locally

With the development configuration and local services in place, run the server from this directory.

```bash
.venv/bin/python app.py
```

The server listens at `http://localhost:8000`. FastAPI’s interactive API documentation is at `/docs`.

See [Local email integration](docs/email-dev-setup.md) for the EmailEngine Docker setup, tunnel, and webhook configuration.

## Database migrations

Apply the PostgreSQL, Neo4j, and MongoDB development schemas before starting Wim.

```bash
PYTHONPATH=.. .venv/bin/python scripts/migrate_databases.py
```

Use `--database postgres`, `--database neo4j`, or `--database mongodb` to apply one migration independently. The command reads the dev database URIs or the `WIM_MIGRATION_POSTGRES_URI`, `WIM_MIGRATION_NEO4J_URI`, and `WIM_MIGRATION_MONGODB_URI` environment overrides. It creates missing PostgreSQL tables, upgrades the existing delegation schema, installs Neo4j indexes and constraints, and initializes MongoDB collections and indexes. MongoDB reads the database name and any explicit port from `mongodb_uri` and uses the `wim` database if the URI omits a database name.

## Next steps

1. Build the Profile page.
2. Test the existing server flows from the CLI.
3. Resume page development with the [Network page specification](docs/network-page.md).
