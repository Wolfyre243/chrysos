from typing import cast

from arq.connections import ArqRedis
from arq.jobs import Job as QueuedJob
from redis.asyncio import ConnectionPool, Redis


def open_queue(redis: Redis) -> ArqRedis:
  """arq's client, on the connections `redis` already has."""
  # redis-py also types the pool as its synchronous one.
  return ArqRedis(cast(ConnectionPool, redis.connection_pool))


async def enqueue(redis: Redis, name: str) -> QueuedJob:
  """Queues one run of the worker's function called `name`."""
  job = await open_queue(redis).enqueue_job(name)
  assert job  # arq returns none only for an id it already has
  return job
