from collections.abc import Mapping

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import JsonValue
from starlette.exceptions import HTTPException

from app.common.errors import AppError, ErrorBody

# The errors the framework raises itself. Chrysos's own are `AppError`s.
HTTP_ERROR_CODES = {404: "not_found", 405: "method_not_allowed"}


def error_response(
  status: int, body: ErrorBody, headers: Mapping[str, str] | None = None
) -> JSONResponse:
  return JSONResponse(body, status, headers)


def add_error_handlers(app: FastAPI) -> None:
  """Makes every failure leave the API as `{code, message, details}`."""

  @app.exception_handler(AppError)
  async def app_error(_: Request, error: AppError) -> JSONResponse:
    return error_response(error.http_status, error.to_dict())

  @app.exception_handler(RequestValidationError)
  async def validation_failed(
    _: Request, error: RequestValidationError
  ) -> JSONResponse:
    # The rejected input is left out, since it may be a password.
    errors: list[JsonValue] = [
      {"loc": list(e["loc"]), "message": e["msg"], "type": e["type"]}
      for e in error.errors()
    ]
    return error_response(
      422,
      {
        "code": "validation_failed",
        "message": "The request is not valid.",
        "details": {"errors": errors},
      },
    )

  @app.exception_handler(HTTPException)
  async def http_error(_: Request, error: HTTPException) -> JSONResponse:
    code = HTTP_ERROR_CODES.get(error.status_code, "http_error")
    return error_response(
      error.status_code,
      {"code": code, "message": error.detail, "details": {}},
      error.headers,
    )

  @app.exception_handler(Exception)
  async def internal_error(_: Request, __: Exception) -> JSONResponse:
    # Starlette raises the exception again once this answers, and uvicorn
    # logs it with its traceback. Logging it here would log it twice.
    return error_response(
      500,
      {
        "code": "internal_error",
        "message": "Something went wrong on the server.",
        "details": {},
      },
    )
