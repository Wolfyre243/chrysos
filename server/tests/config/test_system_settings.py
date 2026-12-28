import pytest
from fastapi import FastAPI

from app.config.system_settings import SystemSettings


@pytest.mark.parametrize("missing", ["DATABASE_URL", "REDIS_URL"])
@pytest.mark.parametrize("blank", [True, False])
async def test_startup_fails_naming_the_missing_setting(
  app: FastAPI, monkeypatch: pytest.MonkeyPatch, missing: str, blank: bool
):
  monkeypatch.setitem(SystemSettings.model_config, "env_file", None)
  if blank:  # as in a fresh copy of .env.example
    monkeypatch.setenv(missing, "")
  else:
    monkeypatch.delenv(missing)

  with pytest.raises(ValueError) as failure:
    async with app.router.lifespan_context(app):
      pass

  assert missing in str(failure.value)
  other = {"DATABASE_URL", "REDIS_URL"} - {missing}
  assert other.pop() not in str(failure.value)
