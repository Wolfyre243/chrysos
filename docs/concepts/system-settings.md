# System settings

How one Chrysos deployment is configured: connection details and secrets, and how each process turns them into running services at startup.

## Settings, wiring and user settings

Three things are easy to confuse:

- System settings say how to reach things: hosts, ports, URLs, API keys, paths. They are set per deployment in `.env` and described on this page.
- Wiring says which [provider](market-data.md#providers) serves each market data capability. It is code in `providers.py`, never a setting (see [wiring](market-data.md#wiring-sources)).
- User settings, such as timezone and the soft enforcement toggle, are rows in Postgres that each user edits in the app (see [users and access](users-and-access.md)).

## `SystemSettings`

One pydantic-settings class, `SystemSettings`, reads environment variables and the `.env` file at the repo root once per process. It lives in `app/config/system_settings.py`.

- `.env` is never committed. `.env.example` is, listing every variable with a value that works in development, or blank for secrets. Docker Compose reads the same `.env`. A blank variable counts as missing.
- Non-secrets have values that work in development, as defaults or in `.env.example`, so a fresh checkout boots once its secrets are filled in.
- `DATABASE_URL` and `REDIS_URL` are required, since nothing runs without them. A process missing either stops at startup with a message naming it.
- Other secrets are optional in the schema. Whatever uses one checks for it in its constructor, so a wired provider or adapter with a missing secret stops the process at startup instead of failing on its first call. A secret for something that isn't wired can stay blank. [Channels](notifications.md#channels) are the exception: they aren't wired, so a blank secret turns the channel off, which is logged at startup.
- Only startup code reads `SystemSettings`. Each provider and adapter takes its own values as constructor arguments and never reads the environment itself, so tests build them with plain values.
- moomoo login credentials live in OpenD's own configuration. Chrysos only knows where OpenD listens.

## Variables

The initial list; it grows with the code.

| Variable              | Default                    | Secret | Used by                                                            |
| --------------------- | -------------------------- | ------ | ------------------------------------------------------------------ |
| `LOG_LEVEL`           | `INFO`                     | No     | Every process; one of `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `DATABASE_URL`        | none, required             | Yes, it holds the password | SQLModel and Alembic; starts with `postgresql+asyncpg://` |
| `REDIS_URL`           | none, required             | No     | Cache, rate limiter and job queue                                  |
| `HISTORY_DIR`         | `./data/history`           | No     | `ParquetHistoryStore` (read-write in `worker`, read-only in `server`) |
| `OPEND_HOST`          | `127.0.0.1`                | No     | `MoomooProvider` (Phase 1)                                         |
| `OPEND_PORT`          | `11111`                    | No     | `MoomooProvider` (Phase 1)                                         |
| `OPENAI_API_KEY`      | none                       | Yes    | `LLMProvider` (Phase 1, news)                                      |
| `DISCORD_WEBHOOK_URL` | none (Discord off)         | Yes, anyone holding it can post | The Discord [channel](notifications.md#channels) |

These are in `.env` too, but aren't part of `SystemSettings`:

| Variable            | Secret                     | Read by                                                                 |
| ------------------- | -------------------------- | ----------------------------------------------------------------------- |
| `POSTGRES_PASSWORD` | Yes                        | Docker Compose only; see [below](#in-compose)                           |
| `TEST_DATABASE_URL` | Yes, it holds the password | The tests; the database name must end in `_test`                        |
| `TEST_REDIS_URL`    | No                         | The tests; the database number can't be 0                               |

The tests recreate their Postgres database and flush their Redis one, so they refuse to start if either URL points at the development one.

On Windows, write `127.0.0.1` rather than `localhost`. Compose publishes on IPv4 only, and trying IPv6 first can stall each new connection for many seconds.

## In Compose

Containers reach Postgres and Redis by service name, not on `127.0.0.1`. So for `migrate`, `server` and `worker`, `compose.yaml` ignores the `DATABASE_URL` and `REDIS_URL` in `.env` and sets its own, building the first from `POSTGRES_PASSWORD`. Every other setting is passed on by name, so a new variable must also be added to `x-server` in `compose.yaml`. The containers never see the rest of `.env`.

`POSTGRES_PASSWORD` goes into a URL as it is, so use only letters and digits. Postgres takes it when its volume is first created. Changing it in `.env` later doesn't change it in Postgres, and the connections fail until both match.

## Startup

Each process builds its services once, at startup: `server` in its FastAPI lifespan, `worker` before its first job, and a backtest or script when it starts.

1. Read `SystemSettings`.
2. Open the Postgres engine and the Redis client, and close both on shutdown. Neither connects until first used. `server` keeps them on `app.state`, and routes get a session through `SessionDep` and the client through `RedisDep`. `worker` passes jobs the session factory in arq's context.
3. `build_infra(settings, redis)` builds [`ProviderInfra`](market-data.md#the-gateway): the Redis client, the rate limiter and the call log that every provider shares.
4. `build_sources(settings, infra)` constructs the wired providers, each checking its own settings, and returns [`Sources`](market-data.md#wiring-sources). Unwired capabilities are logged.
5. Build `MarketData(clock, sources, cache, history)`, with a `LiveClock` in `server` and `worker` and a `ReplayClock` in a backtest.
6. `worker` also calls `build_channels(settings)`, since notifications are raised by its jobs.
7. `server` keeps `MarketData` on `app.state` and routes get it through a FastAPI dependency; `worker` passes it to its jobs. Nothing imports a module-level instance.

Steps 3 to 6 arrive with the features that need them. With all of them in place:

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
  settings = SystemSettings()
  async with (
    open_engine(settings.database_url.get_secret_value()) as engine,
    open_redis(settings.redis_url) as redis,
  ):
    app.state.engine = engine
    app.state.sessions = session_factory(engine)
    app.state.redis = redis
    infra = build_infra(settings, redis)
    sources = build_sources(settings, infra)
    app.state.market_data = MarketData(clock=LiveClock(), sources=sources, ...)
    yield


def get_market_data(request: Request) -> MarketData:
  return request.app.state.market_data
```

## Data model

None. System settings live in the environment, not the database.

## Related

- [Market data](market-data.md#providers) for providers, capabilities and `Sources`
- [Architecture](../architecture.md#configuration) for where configuration sits in the deployment
