from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient

from app.main import create_app


@pytest.fixture(scope="session")
def anyio_backend() -> str:
  return "asyncio"


@pytest.fixture
def log_level() -> str:
  """Override with `parametrize` to run the app at another level."""
  return "INFO"


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch, log_level: str) -> FastAPI:
  # The environment wins over a developer's .env.
  monkeypatch.setenv("LOG_LEVEL", log_level)
  return create_app()


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
  """Sends requests to the app with its lifespan running."""
  async with (
    app.router.lifespan_context(app),
    AsyncClient(
      transport=ASGITransport(app, raise_app_exceptions=False),
      base_url="http://test",
    ) as client,
  ):
    yield client
