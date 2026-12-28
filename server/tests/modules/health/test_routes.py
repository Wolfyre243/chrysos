import asyncio
from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx2 import AsyncClient

from tests.serving import running

# Nothing listens on port 1.
POSTGRES_DOWN = "postgresql+asyncpg://someone:hunter2@127.0.0.1:1/nowhere"
REDIS_DOWN = "redis://someone:hunter2@127.0.0.1:1/0"

both_down = pytest.mark.parametrize(
  ("database_url", "redis_url"), [(POSTGRES_DOWN, REDIS_DOWN)]
)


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


async def test_liveness_answers_ok(client: AsyncClient):
  response = await client.get("/api/health")

  assert response.status_code == 200
  assert response.json() == {"status": "ok"}


@both_down
async def test_liveness_needs_neither_postgres_nor_redis(app: FastAPI):
  async with running(app) as client:
    response = await client.get("/api/health")

  assert response.status_code == 200
  assert response.json() == {"status": "ok"}


async def test_readiness_answers_ok_when_both_answer(client: AsyncClient):
  response = await client.get("/api/health/ready")

  assert response.status_code == 200
  assert response.json() == {"status": "ok"}


@pytest.mark.parametrize("database_url", [POSTGRES_DOWN])
async def test_readiness_names_postgres_when_it_is_down(app: FastAPI):
  async with running(app) as client:
    response = await client.get("/api/health/ready")

  assert response.status_code == 503
  body = response.json()
  assert body["code"] == "not_ready"
  assert body["details"] == {"postgres": "failed", "redis": "ok"}


@pytest.mark.parametrize("redis_url", [REDIS_DOWN])
async def test_readiness_names_redis_when_it_is_down(app: FastAPI):
  async with running(app) as client:
    response = await client.get("/api/health/ready")

  assert response.status_code == 503
  body = response.json()
  assert body["code"] == "not_ready"
  assert body["details"] == {"postgres": "ok", "redis": "failed"}


@both_down
async def test_readiness_reveals_nothing_about_the_failure(
  app: FastAPI, capsys: pytest.CaptureFixture[str]
):
  async with running(app) as client:
    response = await client.get("/api/health/ready")

  assert response.json() == {
    "code": "not_ready",
    "message": "Not every dependency is reachable.",
    "details": {"postgres": "failed", "redis": "failed"},
  }
  assert "hunter2" not in capsys.readouterr().out


async def test_readiness_answers_when_dependencies_hang(
  app: FastAPI, monkeypatch: pytest.MonkeyPatch, silent_port: int
):
  monkeypatch.setenv(
    "DATABASE_URL", f"postgresql+asyncpg://someone@127.0.0.1:{silent_port}/any"
  )
  monkeypatch.setenv("REDIS_URL", f"redis://127.0.0.1:{silent_port}/0")

  async with running(app) as client, asyncio.timeout(5):
    response = await client.get("/api/health/ready")

  assert response.status_code == 503
  assert response.json()["details"] == {
    "postgres": "failed",
    "redis": "failed",
  }
