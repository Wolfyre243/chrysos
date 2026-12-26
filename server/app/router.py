from fastapi import APIRouter

from app.modules.health.routes import router as health_router

router = APIRouter(prefix="/api")
router.include_router(health_router)
