import asyncio
import os
import subprocess
import sys
from pathlib import Path

import asyncpg
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, make_url

from app.config.system_settings import REPO_ROOT

SERVER_ROOT = Path(__file__).parents[1]


class ServiceSettings(BaseSettings):
  """Where the tests' own Postgres database and Redis database are."""

  model_config = SettingsConfigDict(
    env_file=REPO_ROOT / ".env",
    extra="ignore",
    env_ignore_empty=True,
    hide_input_in_errors=True,
  )

  test_database_url: str = Field(default=..., alias="TEST_DATABASE_URL")
  test_redis_url: str = Field(default=..., alias="TEST_REDIS_URL")
  # The development ones, which the tests must stay away from.
  database_url: str | None = Field(default=None, alias="DATABASE_URL")
  redis_url: str | None = Field(default=None, alias="REDIS_URL")

  def check_safe(self) -> None:
    """Raises `ValueError` if the tests could wipe development data."""
    # The name rules hold even where the development URLs aren't set.
    if not (make_url(self.test_database_url).database or "").endswith("_test"):
      raise ValueError("TEST_DATABASE_URL must name a database ending in _test")
    if location(self.test_redis_url)[2] in ("", "0"):
      raise ValueError("TEST_REDIS_URL must not use Redis database 0")

    if self.database_url and (
      location(self.database_url) == location(self.test_database_url)
    ):
      raise ValueError("TEST_DATABASE_URL points at the development database")
    if self.redis_url and (
      location(self.redis_url) == location(self.test_redis_url)
    ):
      raise ValueError("TEST_REDIS_URL points at the development database")


def location(url: str) -> tuple[str, int, str]:
  """Host, port and database, the same for every spelling of one place."""
  parsed = make_url(url)
  host = parsed.host or "localhost"
  if host in ("localhost", "::1"):
    host = "127.0.0.1"
  default_port = 6379 if parsed.drivername.startswith("redis") else 5432
  return host, parsed.port or default_port, parsed.database or ""


def recreate_database(url: str) -> None:
  """Leaves an empty database at `url`, dropping what was there."""
  parsed = make_url(url)
  name = f'"{parsed.database}"'

  async def recreate() -> None:
    connection = await asyncpg.connect(
      as_libpq(parsed.set(database="postgres"))
    )
    try:
      await connection.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
      await connection.execute(f"CREATE DATABASE {name}")
    finally:
      await connection.close()

  asyncio.run(recreate())


def as_libpq(url: URL) -> str:
  return url.set(drivername="postgresql").render_as_string(hide_password=False)


def alembic(database_url: str, *args: str) -> str:
  """Runs the command a developer would, against `database_url`."""
  done = subprocess.run(
    [sys.executable, "-m", "alembic", *args],
    cwd=SERVER_ROOT,
    env=os.environ | {"DATABASE_URL": database_url},
    capture_output=True,
    text=True,
    check=False,
  )
  if done.returncode:
    raise AssertionError(f"alembic {' '.join(args)} failed:\n{done.stderr}")
  return done.stdout
