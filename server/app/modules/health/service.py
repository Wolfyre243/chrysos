import asyncio
import logging
from collections.abc import Awaitable
from typing import Literal

from redis.asyncio import Redis
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.modules.health.errors import NotReady
from app.modules.health.schemas import HealthStatus

# Seconds, for each dependency. Dropping a connection that froze while in use
# can take asyncpg 2 more.
CHECK_TIMEOUT = 1.0

logger = logging.getLogger(__name__)


def liveness() -> HealthStatus:
  """Reports that the process answers, without touching any dependency."""
  return HealthStatus()


async def readiness(session: AsyncSession, redis: Redis) -> HealthStatus:
  """Raises `NotReady` unless Postgres and Redis both answer in time."""
  postgres_status, redis_status = await asyncio.gather(
    check("postgres", ask_postgres(session)),
    check("redis", redis.ping()),
  )
  if "failed" in (postgres_status, redis_status):
    raise NotReady(
      "Not every dependency is reachable.",
      postgres=postgres_status,
      redis=redis_status,
    )
  return HealthStatus()


async def ask_postgres(session: AsyncSession) -> None:
  """Raises whatever keeps Postgres from answering."""
  await session.exec(select(1))


async def check(
  name: str, answer: Awaitable[object]
) -> Literal["ok", "failed"]:
  try:
    async with asyncio.timeout(CHECK_TIMEOUT):
      await answer
  except Exception as error:  # noqa: BLE001 - any failure means not ready
    # The reason goes to the log only, since it can name hosts and users.
    logger.warning("%s isn't reachable: %r", name, error)
    return "failed"
  return "ok"
