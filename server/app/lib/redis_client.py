from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, Request
from redis.asyncio import Redis


@asynccontextmanager
async def open_redis(url: str) -> AsyncGenerator[Redis]:
  """Opens the client and closes it at the end. Connects on first use."""
  redis = Redis.from_url(url)
  try:
    yield redis
  finally:
    await redis.aclose()


def get_redis(request: Request) -> Redis:
  return request.app.state.redis


RedisDep = Annotated[Redis, Depends(get_redis)]
