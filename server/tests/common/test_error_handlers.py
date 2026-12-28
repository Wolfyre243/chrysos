from typing import ClassVar

import pytest
from fastapi import FastAPI, HTTPException
from httpx2 import AsyncClient

from app.common.errors import AppError, ErrorBody
from tests.serving import serve


class TeapotError(AppError):
  code: ClassVar[str] = "teapot"
  http_status: ClassVar[int] = 418


async def test_app_error_uses_its_own_status(app: FastAPI, client: AsyncClient):
  @app.get("/test/teapot")
  async def teapot():
    raise TeapotError("Can't brew coffee.", size="small")

  response = await client.get("/test/teapot")

  assert response.status_code == 418
  assert response.json() == {
    "code": "teapot",
    "message": "Can't brew coffee.",
    "details": {"size": "small"},
  }


async def test_error_rebuilt_from_its_stored_copy_answers_the_same(
  app: FastAPI, client: AsyncClient
):
  stored: ErrorBody = {
    "code": "teapot",
    "message": "Can't brew coffee.",
    "details": {"size": "small"},
  }

  @app.get("/test/stored")
  async def stored_error():
    raise AppError.from_dict(stored)

  response = await client.get("/test/stored")

  assert response.status_code == 418
  assert response.json() == stored


async def test_invalid_request_answers_validation_failed(
  app: FastAPI, client: AsyncClient
):
  @app.get("/test/items/{item_id}")
  async def item(item_id: int):
    return item_id

  response = await client.get("/test/items/abc")

  assert response.status_code == 422
  body = response.json()
  assert body.keys() == {"code", "message", "details"}
  assert body["code"] == "validation_failed"
  [error] = body["details"]["errors"]
  assert error["loc"] == ["path", "item_id"]
  assert error["type"] == "int_parsing"


async def test_unknown_route_answers_not_found(client: AsyncClient):
  response = await client.get("/api/nowhere")

  assert response.status_code == 404
  assert response.json() == {
    "code": "not_found",
    "message": "Not Found",
    "details": {},
  }


async def test_wrong_method_keeps_the_allow_header(client: AsyncClient):
  response = await client.post("/api/health")

  assert response.status_code == 405
  assert response.json()["code"] == "method_not_allowed"
  assert response.headers["allow"] == "GET"


async def test_unexpected_exception_is_logged_but_not_returned(
  app: FastAPI, capsys: pytest.CaptureFixture[str]
):
  @app.get("/test/crash")
  async def crash():
    raise RuntimeError("the secret ingredient")

  async with serve(app) as client:
    response = await client.get("/test/crash")

  assert response.status_code == 500
  body = response.json()
  assert body.keys() == {"code", "message", "details"}
  assert body["code"] == "internal_error"
  assert "secret ingredient" not in response.text

  log = capsys.readouterr().out
  assert log.count("Traceback (most recent call last)") == 1
  assert "RuntimeError: the secret ingredient" in log


async def test_api_schema_describes_the_error_shape(
  app: FastAPI, client: AsyncClient
):
  @app.get("/test/items/{item_id}")
  async def item(item_id: int):
    return item_id

  schema = (await client.get("/api/openapi.json")).json()

  responses = schema["paths"]["/test/items/{item_id}"]["get"]["responses"]
  assert responses.keys() == {"200", "default"}
  ref = responses["default"]["content"]["application/json"]["schema"]["$ref"]
  body = schema["components"]["schemas"][ref.rsplit("/", 1)[-1]]
  assert body["properties"].keys() == {"code", "message", "details"}


async def test_other_http_errors_share_a_fallback_code(
  app: FastAPI, client: AsyncClient
):
  @app.get("/test/closed")
  async def closed():
    raise HTTPException(499, "Client closed request")

  response = await client.get("/test/closed")

  assert response.status_code == 499
  assert response.json() == {
    "code": "http_error",
    "message": "Client closed request",
    "details": {},
  }
