from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).parents[3]

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class SystemSettings(BaseSettings):
  """How this deployment is configured. Only startup code reads it."""

  model_config = SettingsConfigDict(
    env_file=REPO_ROOT / ".env",
    extra="ignore",  # Compose reads variables of its own from the same file
    hide_input_in_errors=True,  # the input holds every secret
  )

  log_level: LogLevel = "INFO"
