from datetime import datetime

from sqlalchemy import DateTime, MetaData, func
from sqlmodel import Field, SQLModel

# Without fixed names Postgres makes up its own, and a later migration has
# nothing reliable to call a constraint it changes or drops.
NAMING_CONVENTION = {
  "pk": "pk_%(table_name)s",
  "uq": "uq_%(table_name)s_%(column_0_N_name)s",
  "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
  "ck": "ck_%(table_name)s_%(constraint_name)s",
  "ix": "ix_%(table_name)s_%(column_0_N_name)s",
}


class Table(SQLModel):
  """Base of every table: `class Ticker(Table, table=True)`.

  Alembic sees the tables of this class only, in any module's `models.py`.
  """

  metadata = MetaData(naming_convention=NAMING_CONVENTION)

  # Reads back what Postgres computed as part of each insert and update. A
  # later read would need an await that attribute access can't do.
  __mapper_args__ = {"eager_defaults": True}

  # Postgres's clock sets both, so they read as None until the insert.
  created_at: datetime = Field(
    default=None,
    nullable=False,
    sa_type=DateTime(timezone=True),
    sa_column_kwargs={"server_default": func.now()},
  )
  updated_at: datetime = Field(
    default=None,
    nullable=False,
    sa_type=DateTime(timezone=True),
    sa_column_kwargs={
      "server_default": func.now(),
      # `now()` would be when the transaction started.
      "onupdate": func.clock_timestamp(),
    },
  )
