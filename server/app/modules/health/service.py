from app.modules.health.schemas import HealthStatus


def liveness() -> HealthStatus:
  """Reports that the process answers, without touching any dependency."""
  return HealthStatus()
