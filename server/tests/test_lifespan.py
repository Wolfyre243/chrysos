import asyncio

import asyncpg
from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy import make_url

from tests.services import ServiceSettings, as_libpq
from tests.serving import running


async def open_connections(services: ServiceSettings) -> tuple[int, int]:
  """How many clients the test databases have, besides the ones asking."""
  postgres = await asyncpg.connect(
    as_libpq(make_url(services.test_database_url))
  )
  redis = Redis.from_url(services.test_redis_url)
  try:
    in_postgres = await postgres.fetchval(
      "SELECT count(*) FROM pg_stat_activity "
      "WHERE datname = current_database() AND pid <> pg_backend_pid() "
      "AND backend_type = 'client backend'"
    )
    number = str(redis.connection_pool.connection_kwargs["db"])
    in_redis = sum(c["db"] == number for c in await redis.client_list()) - 1
  finally:
    await redis.aclose()
    await postgres.close()
  return in_postgres, in_redis


async def test_shutdown_closes_every_connection(
  app: FastAPI, services: ServiceSettings
):
  before = await open_connections(services)

  async with running(app) as client:
    await client.get("/api/health/ready")
    while_running = await open_connections(services)

  async with asyncio.timeout(5):  # servers notice a closed client a bit later
    while await open_connections(services) != before:
      await asyncio.sleep(0.05)
  assert while_running == (before[0] + 1, before[1] + 1)
