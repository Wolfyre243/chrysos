import logging
import re
import subprocess
import sys

import pytest
from fastapi import FastAPI

from tests.serving import serve

LINE = re.compile(
  r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z "
  r"(DEBUG|INFO|WARNING|ERROR|CRITICAL) [\w.]+: .+"
)


async def test_app_and_library_logs_share_one_format_on_stdout(
  app: FastAPI, capsys: pytest.CaptureFixture[str]
):
  @app.get("/test/log")
  async def log():
    logging.getLogger("app.test").info("from the app")

  async with serve(app) as client:
    capsys.readouterr()  # `serve` starts uvicorn's logging after the app's
    await client.get("/test/log")

  captured = capsys.readouterr()
  lines = captured.out.splitlines()
  assert [line for line in lines if not LINE.fullmatch(line)] == []
  assert any("app.test: from the app" in line for line in lines)
  assert any("GET /test/log" in line for line in lines)
  assert captured.err == ""


@pytest.mark.parametrize("log_level", ["WARNING"])
async def test_log_level_comes_from_the_environment(
  app: FastAPI, capsys: pytest.CaptureFixture[str]
):
  @app.get("/test/log")
  async def log():
    logging.getLogger("app.test").info("too quiet")
    logging.getLogger("app.test").warning("loud enough")

  async with serve(app) as client:
    await client.get("/test/log")

  output = capsys.readouterr().out
  assert "loud enough" in output
  assert "too quiet" not in output
  assert "GET /test/log" not in output


def test_startup_logs_share_the_same_format(monkeypatch: pytest.MonkeyPatch):
  monkeypatch.setenv("LOG_LEVEL", "INFO")
  server = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "app.main:app", "--port", "0"],
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True,
  )
  assert server.stdout
  lines: list[str] = []
  try:
    for line in server.stdout:
      lines.append(line.rstrip("\n"))
      if "Uvicorn running on" in line:
        break
  finally:
    server.terminate()
  _, errors = server.communicate(timeout=10)

  assert any("Started server process" in line for line in lines)
  assert any("Uvicorn running on" in line for line in lines), errors
  assert [line for line in lines if not LINE.fullmatch(line)] == []
  assert errors == ""
