import asyncio
import re
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient

LOG_LINE = re.compile(
  r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z "
  r"(DEBUG|INFO|WARNING|ERROR|CRITICAL) [\w.]+: .+"
)


@asynccontextmanager
async def running(app: FastAPI) -> AsyncGenerator[AsyncClient]:
  """Sends requests to the app with its lifespan running."""
  async with (
    app.router.lifespan_context(app),
    AsyncClient(
      transport=ASGITransport(app, raise_app_exceptions=False),
      base_url="http://test",
    ) as client,
  ):
    yield client


@asynccontextmanager
async def serve(app: FastAPI) -> AsyncGenerator[AsyncClient]:
  """Runs the app in a real uvicorn, for tests that read its logs.

  Enter it inside the test. pytest swaps the captured stdout between a
  fixture's setup and the test, which would leave the logs with a closed one.
  """
  server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0))
  serving = asyncio.create_task(server.serve())
  while not server.started:
    if serving.done():
      raise RuntimeError("uvicorn didn't start")
    await asyncio.sleep(0.01)
  port = server.servers[0].sockets[0].getsockname()[1]

  try:
    async with AsyncClient(base_url=f"http://127.0.0.1:{port}") as client:
      yield client
  finally:
    server.should_exit = True
    await serving
