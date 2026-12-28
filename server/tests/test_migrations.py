import asyncio

import asyncpg
import pytest
from sqlalchemy import make_url

from tests.services import ServiceSettings, alembic, as_libpq, recreate_database


@pytest.fixture
def empty_database(services: ServiceSettings) -> str:
  """A database of its own, since the other tests need theirs migrated."""
  url = make_url(services.test_database_url)
  own = url.set(database=f"migrations_{url.database}")
  own_url = own.render_as_string(hide_password=False)
  recreate_database(own_url)
  return own_url


def relations(database_url: str) -> set[str]:
  """Every table, view, index and sequence outside Postgres's own schemas."""

  async def read() -> set[str]:
    connection = await asyncpg.connect(as_libpq(make_url(database_url)))
    try:
      rows = await connection.fetch(
        "SELECT relname FROM pg_class "
        "WHERE relnamespace = 'public'::regnamespace"
      )
      return {row["relname"] for row in rows}
    finally:
      await connection.close()

  return asyncio.run(read())


def test_migrations_run_to_the_latest_and_back(empty_database: str):
  alembic(empty_database, "upgrade", "head")
  assert "(head)" in alembic(empty_database, "current")

  alembic(empty_database, "downgrade", "base")
  assert relations(empty_database) == {"alembic_version", "alembic_version_pkc"}

  alembic(empty_database, "upgrade", "head")  # nothing left in the way


def test_there_is_one_head(services: ServiceSettings):
  heads = alembic(services.test_database_url, "heads").splitlines()

  assert len(heads) == 1


def test_models_match_the_migrations(services: ServiceSettings):
  alembic(services.test_database_url, "check")
