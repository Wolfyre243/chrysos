from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.common.error_handlers import add_error_handlers
from app.common.errors import ErrorBody
from app.common.logging import configure_logging
from app.config.system_settings import SystemSettings
from app.db.session import open_engine, session_factory
from app.lib.redis_client import open_redis
from app.router import router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
  settings = SystemSettings()
  configure_logging(settings.log_level)
  async with (
    open_engine(settings.database_url.get_secret_value()) as engine,
    open_redis(settings.redis_url) as redis,
  ):
    app.state.engine = engine
    app.state.sessions = session_factory(engine)
    app.state.redis = redis
    yield


def create_app() -> FastAPI:
  # The lifespan sets the level. uvicorn logs before running it, and those
  # lines need the same format.
  configure_logging()

  app = FastAPI(
    title="Chrysos",
    lifespan=lifespan,
    # Replaces FastAPI's own 422 body in the schema.
    responses={"default": {"model": ErrorBody, "description": "Any error"}},
    openapi_url="/api/openapi.json",
    docs_url="/api/docs",
    redoc_url=None,
    swagger_ui_oauth2_redirect_url=None,
  )
  add_error_handlers(app)
  app.include_router(router)
  return app


app = create_app()
