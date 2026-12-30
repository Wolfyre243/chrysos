# Chrysos

Chrysos is a command center built for traders, specifically in the stocks and options world. 

It's key philosophy is to abide by playbooks and historical patterns. Hence, every trade recorded, every screener set up, are all based off the rules inside a strategy's playbook.

See [docs/README.md](docs/README.md) for the design documentation.

## Overview

Chrysos is a personal trading platform for stocks and options. Its main job is to make every trade follow a written playbook and get reviewed afterwards, so trading stays consistent and rule driven. The rest of the system feeds that loop by finding candidates, computing numbers brokers don't show, and watching open positions. Chrysos records trades; it never places orders.

It is meant to replace paid tools such as Unusual Whales at close to zero cost. It also knows the user's own trades and results, which those tools can't, and that history is used to tune the rules.

### Principles

1. Playbooks drive everything. One strategy definition feeds the screener, soft enforcement on each entry, management alerts and the weekly review.
2. One rule engine. Screeners, soft enforcement, management triggers and alerts share the same rule format and evaluator.
3. Process over outcome. Reviews grade how closely a trade followed its plan, separately from whether it made money.
4. Record data before it is needed. Option chain history and entry snapshots can't be bought cheaply later, so Chrysos collects them before it needs them: entry snapshots from the first trade, chain snapshots and daily bars from the start of Phase 1.
5. Zero budget first. Use free data and keep LLM spend near USD 5 a month. Pay for more only where a need is proven.

### How the parts fit

- [Playbooks](docs/concepts/playbooks.md) define each strategy as rules, evaluated by the [rule engine](docs/concepts/rule-engine.md).
- [Market data](docs/concepts/market-data.md) and [analytics](docs/concepts/analytics.md) supply the numbers those rules read.
- The [screener](docs/concepts/screener.md) finds candidates that match a playbook.
- The [journal and trade log](docs/concepts/journal-and-trade-log.md) record the plan and what actually happened in each trade.
- [News and digests](docs/concepts/news-and-digests.md) and [alerts](docs/concepts/notifications.md#alerts) watch for things that need the user's attention.
- The [weekly review](docs/concepts/weekly-review.md) grades each trade's process and turns findings into suggestions for the user to apply to their playbooks.
- [Users and access](docs/concepts/users-and-access.md) and [scheduling and time](docs/concepts/scheduling-and-time.md) cover the cross-cutting rules.

See [architecture.md](./docs/architecture.md) for the stack, deployment and external dependencies, and [data-model.md](./docs/references/data-model.md) for the index of entities (each concept page holds its own).

## Running Chrysos

You need [Docker](https://docs.docker.com/get-docker/). To develop, you also need [uv](https://docs.astral.sh/uv/) and [pnpm](https://pnpm.io/).

First copy `.env.example` to `.env` and fill in the blanks. Pick any `POSTGRES_PASSWORD` made of letters and digits, and put the same one in the two database URLs. Postgres takes the password the first time it starts, so choose it before then.

There are two ways to run the backend. Both use the same Postgres and Redis containers and the same data.

| | For | Postgres and Redis | Migrations, server and worker |
| --- | --- | --- | --- |
| Native | Writing code | Docker | On your machine, reloading as you edit |
| Compose | Operating it | Docker | Docker |

Don't run both at once. The two workers would share one queue, so either could take a job.

### Native, for development

```bash
docker compose up -d --wait postgres redis
```

Then, from `server/`:

```bash
uv sync                          # install dependencies
uv run alembic upgrade head      # apply migrations
uv run fastapi dev --port 5175   # server; API docs at http://127.0.0.1:5175/api/docs
```

The worker runs in a second terminal, also from `server/`:

```bash
uv run watchfiles --sigint-timeout 10 app.modules.jobs.worker.start app
```

The client runs in a third, from `client/`, and opens at http://localhost:5173:

```bash
pnpm install
pnpm dev
```

### Compose, for the whole backend

```bash
docker compose up -d --build --wait
```

This builds the image and starts everything in order:

1. `postgres` and `redis` start and become healthy.
2. `migrate` brings the database up to date and exits. `Exited (0)` is its normal state.
3. `server` and `worker` start. If `migrate` failed, they don't.

The client isn't in Compose yet, and the server publishes no port, so for now you check it from inside:

```bash
docker compose exec server python -c "import httpx; print(httpx.get('http://127.0.0.1:5175/api/health/ready').text)"
```

It prints `{"status":"ok"}`, or an error that says which of Postgres and Redis failed.

Day to day:

| To | Run |
| --- | --- |
| See what is running and healthy | `docker compose ps -a` |
| Follow the logs | `docker compose logs -f server worker` |
| See why a migration failed | `docker compose logs migrate` |
| Update after pulling new code | `docker compose up -d --build --wait` |
| Switch to native development | `docker compose stop server worker` |
| Stop everything and keep the data | `docker compose down` |
| Open a database prompt | `docker compose exec postgres psql -U chrysos` |

`docker compose down -v` also deletes the volume, and with it all your data.

### Migrations

The tables are defined twice: as Python classes in each feature's `models.py`, and as real tables in Postgres. Editing a class doesn't touch the database. A migration is a small script that makes the change there, and [Alembic](https://alembic.sqlalchemy.org/) writes and runs them. They are in `server/migrations/versions/` and are committed with the code that needs them.

Each one names the migration before it, so together they form a chain. The newest is called `head`. With a second migration, for example, it would be:

```text
(empty database) -> a9ca730f76f6 "empty first revision" -> 77c738139157 "add ticker" (head)
```

Postgres remembers where it is in that chain, in a table called `alembic_version` with a single row:

```text
 version_num
--------------
 a9ca730f76f6
```

`alembic upgrade head` reads that row, runs every migration after it in order, and updates the row. Here it would run only "add ticker". If the database is already at `head` it does nothing, so it is always safe to run again. A migration that fails is rolled back, leaving the database as it was.

**Changing a table.** From `server/`, with Postgres running and up to date:

1. Edit or add the class in the feature's `models.py`. Tables subclass `Table`:

   ```python
   class Ticker(Table, table=True):
     symbol: str = Field(primary_key=True)
     name: str
   ```

2. Let Alembic compare the classes with your database and write the difference:

   ```bash
   uv run alembic revision --autogenerate -m "add ticker"
   ```

3. Read the new file. `upgrade()` makes the change and `downgrade()` undoes it; this one, shortened:

   ```python
   def upgrade() -> None:
     op.create_table("ticker", sa.Column("symbol", ...), sa.Column("name", ...))


   def downgrade() -> None:
     op.drop_table("ticker")
   ```

   Autogenerate can't tell a rename from dropping one column and adding another, which would lose the data. Fix those by hand.

4. Apply it, then commit it together with the model:

   ```bash
   uv run alembic upgrade head
   ```

Once a migration is on `main`, don't edit it. Databases that already ran it won't run it again, so add a new one.

**Other commands**, also from `server/`:

| To | Run |
| --- | --- |
| See where your database is | `uv run alembic current` |
| List the chain | `uv run alembic history` |
| Check that no model changed without a migration, as CI does | `uv run alembic check` |
| Undo the latest migration, for example before switching branches | `uv run alembic downgrade -1` |

Undoing a migration that added a table or column deletes the data in it.

**Who runs them.** Natively, you do. In Compose, `migrate` does each time you start the whole stack. The server and worker never do, because they start together and would both try. To look at a Compose database, or undo a migration in it, run `current`, `history` or `downgrade` through `migrate`:

```bash
docker compose run --rm migrate alembic current
```

Write new migrations natively, since the container can't save files to your checkout. After a downgrade, the next full `docker compose up` applies the migration again unless you have switched to code without it.
