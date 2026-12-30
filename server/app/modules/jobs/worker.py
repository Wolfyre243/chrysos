import argparse
import asyncio
import contextlib
import signal
import sys
from collections.abc import Generator
from typing import Any

from arq.constants import default_queue_name, health_check_key_suffix
from arq.worker import Worker, func

from app.common.logging import configure_logging
from app.config.system_settings import SystemSettings
from app.db.session import Sessions, open_engine, session_factory
from app.lib.redis_client import open_redis
from app.modules.health import service as health
from app.modules.jobs.queue import open_queue

# Seconds a stopped worker gives its jobs to finish before it gives them back.
# Giving one back can take a few more, and Compose kills the worker 20 seconds
# after asking it to stop.
STOP_WAIT = 5

# Seconds between health reports. A stuck worker's last one expires a second
# after the next was due.
HEALTH_INTERVAL = 30


async def ping(ctx: dict[str, Any]) -> str:
  """The example job, until the dispatcher brings the first real one."""
  sessions: Sessions = ctx["sessions"]
  async with sessions() as session:
    await health.ask_postgres(session)
  return "pong"


async def run_worker(settings: SystemSettings, *, burst: bool = False) -> None:
  """Runs jobs until stopped or, with `burst`, until the queue is empty."""
  async with (
    open_engine(settings.database_url.get_secret_value()) as engine,
    open_redis(settings.redis_url) as redis,
  ):
    worker = Worker(
      [func(ping, keep_result=60, timeout=10)],
      redis_pool=open_queue(redis),
      ctx={"sessions": session_factory(engine)},
      burst=burst,
      keep_result=0,
      job_completion_wait=STOP_WAIT,
      health_check_interval=HEALTH_INTERVAL,
    )
    with stopped_by_windows_signals(worker):
      try:
        await worker.async_run()
      except asyncio.CancelledError:
        pass  # how arq ends a worker that was told to stop
      finally:
        await worker.close()


@contextlib.contextmanager
def stopped_by_windows_signals(worker: Worker) -> Generator[None]:
  """Stops the worker on a signal, as arq itself does except on Windows.

  Its event loops there can't take signal handlers, so without this Ctrl+C
  would end the process in the middle of a job.
  """
  if sys.platform != "win32":
    yield
    return

  loop = asyncio.get_running_loop()

  def stop(signum: int, _: object) -> None:
    loop.call_soon_threadsafe(
      worker.handle_sig_wait_for_completion, signal.Signals(signum)
    )

  signums = (signal.SIGINT, signal.SIGTERM, signal.SIGBREAK)
  previous = {signum: signal.signal(signum, stop) for signum in signums}
  try:
    yield
  finally:
    for signum, handler in previous.items():
      signal.signal(signum, handler)


async def is_healthy(settings: SystemSettings) -> bool:
  """Whether a running worker's last health report still stands."""
  async with open_redis(settings.redis_url) as redis:
    return await redis.exists(default_queue_name + health_check_key_suffix) > 0


def start() -> None:
  settings = SystemSettings()
  configure_logging(settings.log_level)
  asyncio.run(run_worker(settings))


if __name__ == "__main__":
  parser = argparse.ArgumentParser(description="Runs background jobs.")
  parser.add_argument(
    "--check",
    action="store_true",
    help="exit with 0 if a running worker is healthy and 1 if not",
  )
  if not parser.parse_args().check:
    start()
  elif not asyncio.run(is_healthy(SystemSettings())):
    sys.exit("No worker has reported its health lately.")
