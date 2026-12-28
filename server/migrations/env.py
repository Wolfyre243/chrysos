import asyncio
from importlib import import_module
from pathlib import Path

from alembic import context
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.common.logging import configure_logging
from app.config.system_settings import SystemSettings
from app.db.base import Table

SERVER_ROOT = Path(__file__).parents[1]


def import_models() -> None:
  """Imports every feature's `models.py`, which registers its tables."""
  for path in sorted((SERVER_ROOT / "app/modules").rglob("models.py")):
    module = path.relative_to(SERVER_ROOT).with_suffix("")
    import_module(".".join(module.parts))


def migrate(connection: Connection) -> None:
  context.configure(connection=connection, target_metadata=Table.metadata)
  with context.begin_transaction():
    context.run_migrations()


async def connect_and_migrate(url: str) -> None:
  engine = create_async_engine(url, poolclass=NullPool)
  async with engine.connect() as connection:
    await connection.run_sync(migrate)
  await engine.dispose()


if context.is_offline_mode():
  raise SystemExit("Offline mode isn't supported.")

settings = SystemSettings()
configure_logging(settings.log_level)
import_models()
asyncio.run(connect_and_migrate(settings.database_url.get_secret_value()))
