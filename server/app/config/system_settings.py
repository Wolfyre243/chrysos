from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).parents[3]

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class SystemSettings(BaseSettings):
  """How this deployment is configured. Only startup code reads it."""

  model_config = SettingsConfigDict(
    env_file=REPO_ROOT / ".env",
    extra="ignore",  # Compose reads variables of its own from the same file
    env_ignore_empty=True,  # a blank line in .env means missing, not ""
    hide_input_in_errors=True,  # the input holds every secret
  )

  # The alias is what an error about a missing setting calls it. The `...`
  # tells Pyright that `SystemSettings()` may leave these to the environment.
  database_url: SecretStr = Field(default=..., alias="DATABASE_URL")
  redis_url: str = Field(default=..., alias="REDIS_URL")
  log_level: LogLevel = "INFO"
