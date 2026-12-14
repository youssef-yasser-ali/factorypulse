import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import app.models  # noqa: F401  Ensure all SQLAlchemy models are registered
from app.api import ai, alerts, assets, auth, dashboard, telemetry, work_orders, ws
from app.core.config import get_settings
from app.core.database import Base, engine
from app.services.ai_pipeline import wait_for_pending_ai_jobs
from app.services.ai_scheduler import run_ai_scheduler
from app.services.mqtt_worker import run_mqtt_listener

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()

    if settings.auto_create_tables:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    mqtt_task: asyncio.Task | None = None
    if settings.mqtt_enabled:
        mqtt_task = asyncio.create_task(run_mqtt_listener())

    scheduler_task: asyncio.Task | None = None
    if settings.ai_scheduler_enabled:
        scheduler_task = asyncio.create_task(run_ai_scheduler())

    try:
        yield
    finally:
        if scheduler_task is not None:
            scheduler_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await scheduler_task
        if mqtt_task is not None:
            mqtt_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await mqtt_task
        await wait_for_pending_ai_jobs()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "FactoryPulse AI-Powered Smart Manufacturing & Predictive Maintenance Backend. "
            "Supports REST APIs, WebSocket live streams, HTTP & MQTT IoT edge ingestion, "
            "and pluggable external AI service integration."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    api_prefix = "/api/v1"
    app.include_router(auth.router, prefix=api_prefix)
    app.include_router(dashboard.router, prefix=api_prefix)
    app.include_router(assets.router, prefix=api_prefix)
    app.include_router(telemetry.router, prefix=api_prefix)
    app.include_router(ai.router, prefix=api_prefix)
    app.include_router(alerts.router, prefix=api_prefix)
    app.include_router(work_orders.router, prefix=api_prefix)
    app.include_router(ws.router)

    @app.get("/health", tags=["Health"])
    async def health():
        return {
            "status": "ok",
            "service": settings.app_name,
            "version": settings.app_version,
            "ai_mode": settings.ai_mode,
            "ai_scheduler_enabled": settings.ai_scheduler_enabled,
            "mqtt_enabled": settings.mqtt_enabled,
        }

    return app


app = create_app()
