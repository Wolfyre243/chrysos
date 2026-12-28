import asyncio
from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx2 import AsyncClient
from redis.asyncio import Redis

from app.config.system_settings import SystemSettings
from app.lib.redis_client import open_redis
from app.main import create_app
from tests.services import (
  ServiceSettings,
  alembic,
  flush_redis,
  recreate_database,
)
from tests.serving import running


def pytest_sessionstart() -> None:
  try:
    ServiceSettings().check_safe()
  except ValueError as error:
    pytest.exit(f"Refusing to run the tests: {error}", returncode=1)


@pytest.fixture(scope="session")
def anyio_backend() -> str:
  return "asyncio"


@pytest.fixture(scope="session")
def services() -> ServiceSettings:
  """The tests' own Postgres, migrated from empty to the latest, and Redis.

  Both start empty, whatever an interrupted run left behind.
  """
  services = ServiceSettings()
  recreate_database(services.test_database_url)
  asyncio.run(flush_redis(services.test_redis_url))
  alembic(services.test_database_url, "upgrade", "head")
  return services


@pytest.fixture
def log_level() -> str:
  """Override with `parametrize` to run the app at another level."""
  return "INFO"


@pytest.fixture
def database_url(services: ServiceSettings) -> str:
  """Override with `parametrize` to run the app without its database."""
  return services.test_database_url


@pytest.fixture
def redis_url(services: ServiceSettings) -> str:
  """Override with `parametrize` to run the app without its Redis."""
  return services.test_redis_url


@pytest.fixture
def environment(
  monkeypatch: pytest.MonkeyPatch,
  log_level: str,
  database_url: str,
  redis_url: str,
) -> None:
  # The environment wins over a developer's .env.
  monkeypatch.setenv("LOG_LEVEL", log_level)
  monkeypatch.setenv("DATABASE_URL", database_url)
  monkeypatch.setenv("REDIS_URL", redis_url)


@pytest.fixture
def settings(environment: None) -> SystemSettings:
  return SystemSettings()


@pytest.fixture
async def redis(services: ServiceSettings) -> AsyncIterator[Redis]:
  """The tests' own Redis, flushed afterwards. Worker tests enqueue here."""
  async with open_redis(services.test_redis_url) as redis:
    yield redis
    await redis.flushdb()


@pytest.fixture
def app(environment: None) -> FastAPI:
  return create_app()


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
  """Sends requests to the running app, then undoes what they wrote.

  Every session shares one connection inside a transaction that is never
  committed. A commit in the app only ends a savepoint.
  """
  async with (
    running(app) as client,
    app.state.engine.connect() as connection,
    connection.begin() as transaction,
  ):
    app.state.sessions.configure(
      bind=connection, join_transaction_mode="create_savepoint"
    )
    yield client
    await transaction.rollback()
    await app.state.redis.flushdb()


@pytest.fixture
async def silent_port() -> AsyncIterator[int]:
  """A port that accepts connections and never answers."""

  async def say_nothing(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter
  ) -> None:
    await reader.read()
    writer.close()

  server = await asyncio.start_server(say_nothing, "127.0.0.1", 0)
  yield server.sockets[0].getsockname()[1]
  server.close()
