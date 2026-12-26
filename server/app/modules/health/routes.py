from fastapi import APIRouter

from app.modules.health import service
from app.modules.health.schemas import HealthStatus

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
async def liveness() -> HealthStatus:
  return service.liveness()
