# Wim server

Wim gives users an AI representative that can initiate and handle email conversations within the permissions they set. Users can connect a mailbox or use their dedicated AgentMail address, assign an Objective, or delegate a pending Ticket.

## Run Wim with Codex

Run these commands from the repository's `server/` directory. Use Python 3.14 and Docker for the local EmailEngine setup.

1. Create the virtual environment and install dependencies.

   ```bash
   python3.14 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   ```

2. Make PostgreSQL, Redis, Neo4j, and MongoDB reachable from the server. Supply the environment variables referenced in `config/yaml_files/dev.yaml`, or copy it to the ignored `config/yaml_files/dev.local.yaml` and configure that copy. Use a UUID for the Wim private key. Use the AgentMail API key and separate received and events webhook signing secrets. See the [local email setup](docs/email-dev-setup.md) for EmailEngine, webhook registration, and Google Calendar.
3. For a fresh development database, apply the migrations.

   ```bash
   PYTHONPATH=.. WIM_ENV=dev .venv/bin/python scripts/migrate_databases.py
   ```

4. Start the API and static client together.

   ```bash
   PYTHONPATH=.. WIM_ENV=dev .venv/bin/python -B -m uvicorn server.app:app \
     --host 127.0.0.1 --port 8000 --no-access-log
   ```

   In Codespaces, bind to `0.0.0.0` and use the forwarded port 8000 URL. For another HTTPS tunnel, set `WIM_MCP_PUBLIC_URL` to its public origin before startup if testing MCP. Use the same HTTPS origin for the relevant OAuth and webhook callbacks.

5. Open [the Wim client](http://localhost:8000/mockup/) or [the API docs](http://localhost:8000/docs). For a quick smoke test, check the client and OAuth discovery.

   ```bash
   curl -fsS http://localhost:8000/mockup/ -o /dev/null
   curl -fsS http://localhost:8000/.well-known/oauth-protected-resource/mcp
   ```

For a Codex run, keep Uvicorn running and report the client URL, API documentation URL, and any unavailable dependencies. Keep credentials in environment variables or ignored local files. Use read-only smoke checks unless the user authorizes a live email test.

## Database migrations

The migration command supports `--database postgres`, `--database neo4j`, and `--database mongodb` for individual stores. It reads the dev database URIs or the `WIM_MIGRATION_POSTGRES_URI`, `WIM_MIGRATION_NEO4J_URI`, and `WIM_MIGRATION_MONGODB_URI` overrides. It creates missing PostgreSQL tables, upgrades the delegation schema, installs Neo4j indexes and constraints, and initializes MongoDB collections and indexes. MongoDB uses the `wim` database when the URI omits a database name.

## Related docs

- [Connect Claude or ChatGPT to Wim](docs/mcp-setup.md)
- [Network page specification](docs/network-page.md)
