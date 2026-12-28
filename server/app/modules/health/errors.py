from typing import ClassVar

from app.common.errors import AppError


class NotReady(AppError):
  """A dependency can't be reached. `details` marks each `ok` or `failed`."""

  code: ClassVar[str] = "not_ready"
  http_status: ClassVar[int] = 503
