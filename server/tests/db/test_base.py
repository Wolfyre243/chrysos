from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx2 import AsyncClient
from sqlalchemy import text
from sqlmodel import Field, select

from app.db.base import Table
from app.db.session import SessionDep


class Gadget(Table, table=True):
  id: int | None = Field(default=None, primary_key=True)
  name: str = Field(unique=True)
  parent_id: int | None = Field(default=None, foreign_key="gadget.id")


@pytest.fixture
async def gadgets(app: FastAPI, client: AsyncClient) -> AsyncIterator[None]:
  """Routes over a table that lasts as long as the test."""

  @app.post("/test/table")
  async def create_table(session: SessionDep):
    connection = await session.connection()
    await connection.run_sync(
      lambda sync: Table.metadata.tables["gadget"].create(sync)
    )
    await session.commit()

  @app.post("/test/gadgets/{name}")
  async def create(name: str, session: SessionDep) -> Gadget:
    gadget = Gadget(name=name)
    session.add(gadget)
    await session.commit()
    return gadget

  @app.patch("/test/gadgets/{name}")
  async def rename(name: str, to: str, session: SessionDep) -> Gadget:
    query = select(Gadget).where(Gadget.name == name)
    gadget = (await session.exec(query)).one()
    gadget.name = to
    await session.commit()
    return gadget

  @app.get("/test/names")
  async def names(session: SessionDep) -> list[str]:
    return list(await session.exec(select(Gadget.name)))

  @app.get("/test/constraints")
  async def constraints(session: SessionDep) -> list[str]:
    connection = await session.connection()
    query = (
      "SELECT conname FROM pg_constraint "
      "WHERE conrelid = 'gadget'::regclass AND contype IN ('p', 'u', 'f')"
    )
    return list(await connection.scalars(text(query)))

  @app.get("/test/column-types")
  async def column_types(session: SessionDep) -> dict[str, str]:
    connection = await session.connection()
    query = (
      "SELECT column_name, data_type FROM information_schema.columns "
      "WHERE table_name = 'gadget' AND is_nullable = 'NO'"
    )
    return {
      row.column_name: row.data_type
      for row in await connection.execute(text(query))
    }

  assert (await client.post("/test/table")).status_code == 200
  yield


@pytest.mark.usefixtures("gadgets")
async def test_constraints_are_named_by_convention(client: AsyncClient):
  response = await client.get("/test/constraints")

  assert set(response.json()) == {
    "pk_gadget",
    "uq_gadget_name",
    "fk_gadget_parent_id_gadget",
  }


@pytest.mark.usefixtures("gadgets")
async def test_timestamps_are_required_timestamptz(client: AsyncClient):
  types = (await client.get("/test/column-types")).json()

  assert types["created_at"] == "timestamp with time zone"
  assert types["updated_at"] == "timestamp with time zone"


@pytest.mark.usefixtures("gadgets")
async def test_a_row_records_when_it_was_created_and_updated(
  client: AsyncClient,
):
  created = (await client.post("/test/gadgets/cog")).json()
  renamed = (await client.patch("/test/gadgets/cog?to=gear")).json()

  created_at = datetime.fromisoformat(created["created_at"])
  assert created_at.utcoffset() == timedelta(0)
  assert abs(datetime.now(UTC) - created_at) < timedelta(minutes=1)
  assert created["updated_at"] == created["created_at"]

  assert renamed["name"] == "gear"
  assert renamed["created_at"] == created["created_at"]
  assert datetime.fromisoformat(renamed["updated_at"]) > created_at


@pytest.mark.usefixtures("gadgets")
@pytest.mark.parametrize("run", [1, 2])
async def test_writes_are_rolled_back_after_each_test(
  client: AsyncClient, run: int
):
  await client.post("/test/gadgets/cog")

  # The second run would find the first one's gadget, or fail on its table.
  assert (await client.get("/test/names")).json() == ["cog"]
