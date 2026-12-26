import logging
import logging.config
import time


class LineFormatter(logging.Formatter):
  """One plain text line per record, stamped in UTC."""

  converter = time.gmtime
  default_time_format = "%Y-%m-%dT%H:%M:%S"
  default_msec_format = "%s.%03dZ"


# Libraries that install handlers of their own. Theirs are dropped so that
# every record reaches the root handler.
LIBRARY_LOGGERS = ("uvicorn", "uvicorn.access", "uvicorn.error")


def configure_logging(level: str = "INFO") -> None:
  logging.config.dictConfig(
    {
      "version": 1,
      "disable_existing_loggers": False,
      "formatters": {
        "line": {
          "()": LineFormatter,
          "format": "%(asctime)s %(levelname)s %(name)s: %(message)s",
        }
      },
      "handlers": {
        "stdout": {
          "class": "logging.StreamHandler",
          "stream": "ext://sys.stdout",
          "formatter": "line",
        }
      },
      "root": {"level": level, "handlers": ["stdout"]},
      "loggers": {
        name: {"level": "NOTSET", "handlers": [], "propagate": True}
        for name in LIBRARY_LOGGERS
      },
    }
  )
