from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import (
  AsyncEngine,
  async_sessionmaker,
  create_async_engine,
)
from sqlmodel.ext.asyncio.session import AsyncSession

type Sessions = async_sessionmaker[AsyncSession]


@asynccontextmanager
async def open_engine(url: str) -> AsyncGenerator[AsyncEngine]:
  """Opens the engine and closes it at the end. Connects on first use."""
  # A connection that died while idle, as when Postgres restarts, is replaced
  # instead of failing the request that picks it up.
  engine = create_async_engine(url, pool_pre_ping=True)
  try:
    yield engine
  finally:
    await engine.dispose()


def session_factory(engine: AsyncEngine) -> Sessions:
  # Rows stay readable after a commit. Reloading an expired one would need an
  # await that attribute access can't do.
  return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
  """One session per request. Whatever isn't committed is rolled back."""
  sessions: Sessions = request.app.state.sessions
  async with sessions() as session:
    yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]
