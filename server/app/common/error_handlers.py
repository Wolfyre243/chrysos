from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import JsonValue
from starlette.exceptions import HTTPException

from app.common.errors import AppError, ErrorBody


def add_error_handlers(app: FastAPI) -> None:
  """Makes every failure leave the API as `{code, message, details}`."""

  @app.exception_handler(AppError)
  async def app_error(_: Request, error: AppError) -> JSONResponse:
    return JSONResponse(error.to_dict(), error.http_status)

  @app.exception_handler(RequestValidationError)
  async def validation_failed(
    _: Request, error: RequestValidationError
  ) -> JSONResponse:
    # The rejected input is left out, since it may be a password.
    errors: list[JsonValue] = [
      {"loc": list(e["loc"]), "message": e["msg"], "type": e["type"]}
      for e in error.errors()
    ]
    body: ErrorBody = {
      "code": "validation_failed",
      "message": "The request is not valid.",
      "details": {"errors": errors},
    }
    return JSONResponse(body, 422)

  @app.exception_handler(HTTPException)
  async def http_error(_: Request, error: HTTPException) -> JSONResponse:
    # Raised by the framework, such as for an unknown route.
    body: ErrorBody = {
      "code": HTTPStatus(error.status_code).name.lower(),
      "message": error.detail,
      "details": {},
    }
    return JSONResponse(body, error.status_code, error.headers)

  @app.exception_handler(Exception)
  async def internal_error(_: Request, __: Exception) -> JSONResponse:
    # Starlette raises the exception again once this answers, and uvicorn
    # logs it with its traceback. Logging it here would log it twice.
    body: ErrorBody = {
      "code": "internal_error",
      "message": "Something went wrong on the server.",
      "details": {},
    }
    return JSONResponse(body, 500)
