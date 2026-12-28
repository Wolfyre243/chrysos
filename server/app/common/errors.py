from typing import ClassVar, TypedDict

from pydantic import JsonValue


class ErrorBody(TypedDict):
  """The one shape an error has outside the code that raised it."""

  code: str
  message: str
  details: dict[str, JsonValue]


ERRORS: dict[str, type["AppError"]] = {}  # by code, filled by AppError


class AppError(Exception):
  """Base of every error Chrysos raises. Each area defines its own."""

  code: ClassVar[str]  # stable snake_case, such as "provider_failed"
  http_status: ClassVar[int] = 500

  def __init_subclass__(cls, **kwargs: object):
    super().__init_subclass__(**kwargs)
    if "code" in cls.__dict__:  # an area's base class has none
      ERRORS[cls.code] = cls

  def __init__(self, message: str, **details: JsonValue):
    super().__init__(message)
    self.message = message
    self.details = details

  def to_dict(self) -> ErrorBody:
    return {
      "code": self.code,
      "message": self.message,
      "details": self.details,
    }

  @classmethod
  def from_dict(cls, body: ErrorBody) -> "AppError":
    """Rebuilds an error from its stored copy."""
    return ERRORS[body["code"]](body["message"], **body["details"])
