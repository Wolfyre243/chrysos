import asyncio
import signal
import subprocess
import sys

import pytest
from redis.asyncio import Redis

from app.config.system_settings import SystemSettings
from app.modules.jobs.queue import enqueue
from app.modules.jobs.worker import run_worker
from tests.services import POSTGRES_DOWN, SERVER_ROOT
from tests.serving import LOG_LINE

COMMAND = [sys.executable, "-m", "app.modules.jobs.worker"]


async def test_ping_answers_pong(redis: Redis, settings: SystemSettings):
  job = await enqueue(redis, "ping")

  await run_worker(settings, burst=True)

  assert await job.result(timeout=1) == "pong"


@pytest.mark.parametrize("database_url", [POSTGRES_DOWN])
async def test_ping_fails_when_postgres_is_down(
  redis: Redis, settings: SystemSettings
):
  job = await enqueue(redis, "ping")

  await run_worker(settings, burst=True)

  with pytest.raises(OSError):
    await job.result(timeout=1)


async def test_a_stopped_worker_gives_back_the_job_it_cannot_finish(
  redis: Redis,
  settings: SystemSettings,
  monkeypatch: pytest.MonkeyPatch,
  silent_port: int,
):
  monkeypatch.setenv(
    "DATABASE_URL", f"postgresql+asyncpg://someone@127.0.0.1:{silent_port}/any"
  )
  stuck = asyncio.create_task(run_worker(SystemSettings()))
  job = await enqueue(redis, "ping")
  async with asyncio.timeout(5):
    while await job.status() != "in_progress":
      await asyncio.sleep(0.05)

  signal.raise_signal(signal.SIGTERM)
  async with asyncio.timeout(10):
    await stuck

  assert await job.status() == "queued"
  await run_worker(settings, burst=True)
  assert await job.result(timeout=1) == "pong"


async def test_the_worker_process_runs_reports_health_and_stops(
  redis: Redis, environment: None
):
  if sys.platform == "win32":
    # The only stop signal Windows can send to a process of its own group.
    stop_signal = signal.CTRL_BREAK_EVENT
    flags = subprocess.CREATE_NEW_PROCESS_GROUP
  else:
    stop_signal = signal.SIGTERM
    flags = 0
  worker = await asyncio.create_subprocess_exec(
    *COMMAND,
    cwd=SERVER_ROOT,
    creationflags=flags,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
  )
  try:
    job = await enqueue(redis, "ping")
    assert await job.result(timeout=20) == "pong"
    assert is_healthy()

    worker.send_signal(stop_signal)
    async with asyncio.timeout(10):
      output, errors = await worker.communicate()
  finally:
    if worker.returncode is None:
      worker.kill()

  assert worker.returncode == 0
  assert errors == b""
  lines = output.decode().splitlines()
  assert [line for line in lines if not LOG_LINE.fullmatch(line)] == []
  assert any("ping" in line for line in lines)
  assert not is_healthy()


def is_healthy() -> bool:
  """What the worker's health check command says."""
  done = subprocess.run(
    [*COMMAND, "--check"], cwd=SERVER_ROOT, capture_output=True, check=False
  )
  return done.returncode == 0
