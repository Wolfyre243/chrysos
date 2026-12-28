import os
import subprocess
import sys

import pytest

from tests.services import SERVER_ROOT

POSTGRES = "postgresql+asyncpg://chrysos@"


@pytest.mark.parametrize(
  ("variables", "reason"),
  [
    pytest.param(
      {"TEST_DATABASE_URL": f"{POSTGRES}127.0.0.1/chrysos"},
      "TEST_DATABASE_URL must name a database ending in _test",
      id="not a test database",
    ),
    pytest.param(
      {
        "DATABASE_URL": f"{POSTGRES}localhost/chrysos_test",
        "TEST_DATABASE_URL": f"{POSTGRES}127.0.0.1:5432/chrysos_test",
      },
      "TEST_DATABASE_URL points at the development database",
      id="development database under another name for the host",
    ),
    pytest.param(
      {"TEST_REDIS_URL": "redis://127.0.0.1:6379"},
      "TEST_REDIS_URL must not use Redis database 0",
      id="default Redis database",
    ),
    pytest.param(
      {"TEST_REDIS_URL": "redis://127.0.0.1:6379/test"},
      "TEST_REDIS_URL must not use Redis database 0",
      id="Redis database that isn't a number, read as 0",
    ),
    pytest.param(
      {"TEST_REDIS_URL": "redis://127.0.0.1:6379/1?db=0"},
      "TEST_REDIS_URL must not use Redis database 0",
      id="Redis database overridden by a parameter",
    ),
    pytest.param(
      {"TEST_DATABASE_URL": f"{POSTGRES}127.0.0.1/x_test?database=chrysos"},
      "TEST_DATABASE_URL must not have parameters",
      id="Postgres database overridden by a parameter",
    ),
    pytest.param(
      {
        "REDIS_URL": "redis://localhost/3",
        "TEST_REDIS_URL": "redis://127.0.0.1:6379/3",
      },
      "TEST_REDIS_URL points at the development database",
      id="development Redis database",
    ),
  ],
)
def test_the_tests_refuse_to_start_against_development(
  variables: dict[str, str], reason: str
):
  done = subprocess.run(
    [sys.executable, "-m", "pytest", "--collect-only", "-q"],
    cwd=SERVER_ROOT,
    env=os.environ | variables,
    capture_output=True,
    text=True,
    check=False,
  )

  assert done.returncode == 1
  assert f"Refusing to run the tests: {reason}" in done.stdout + done.stderr
