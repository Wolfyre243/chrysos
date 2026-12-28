from fastapi import APIRouter

from app.db.session import SessionDep
from app.lib.redis_client import RedisDep
from app.modules.health import service
from app.modules.health.schemas import HealthStatus

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
async def liveness() -> HealthStatus:
  return service.liveness()


@router.get("/ready")
async def readiness(session: SessionDep, redis: RedisDep) -> HealthStatus:
  return await service.readiness(session, redis)
