"""FastAPI application entrypoint and lifecycle wiring."""

from __future__ import annotations

import asyncio
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncEngine

from app.api.v1.health import build_health_response, build_readiness_response
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.db.session import close_db, get_engine, get_session_factory, init_db
from app.worker import EvaluationWorker
from app.schemas.common import WelcomeResponse
from app.schemas.health import HealthResponse, ReadinessResponse


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the VoiceGuard FastAPI application."""
    app_settings = settings or get_settings()

    configure_logging(
        log_level=app_settings.LOG_LEVEL,
        log_format=app_settings.effective_log_format,
    )
    logger = get_logger(__name__)

    async def run_embedded_worker(worker: EvaluationWorker) -> None:
        """Run the PostgreSQL queue worker inside a single web instance."""
        while True:
            try:
                await worker.run_continuously(
                    poll_interval=app_settings.WORKER_POLL_INTERVAL_SECONDS
                )
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("embedded_evaluation_worker_loop_failed")
                await asyncio.sleep(max(app_settings.WORKER_POLL_INTERVAL_SECONDS, 5.0))

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "application_starting",
            service=app_settings.APP_NAME,
            version=app_settings.APP_VERSION,
            environment=app_settings.APP_ENV,
        )
        init_db(app_settings)
        app_instance.state.settings = app_settings
        worker_task: asyncio.Task[None] | None = None
        if app_settings.RUN_EVALUATION_WORKER:
            sessions = get_session_factory()
            if sessions is None:
                raise RuntimeError(
                    "RUN_EVALUATION_WORKER requires a configured DATABASE_URL."
                )
            worker = EvaluationWorker(
                sessions,
                worker_id=f"{socket.gethostname()}:embedded-api-worker",
                settings=app_settings,
            )
            worker_task = asyncio.create_task(
                run_embedded_worker(worker),
                name="voiceguard-embedded-evaluation-worker",
            )
            logger.info(
                "embedded_evaluation_worker_started",
                poll_interval=app_settings.WORKER_POLL_INTERVAL_SECONDS,
            )
        logger.info("application_started")
        try:
            yield
        finally:
            logger.info("application_shutting_down")
            if worker_task is not None:
                worker_task.cancel()
                try:
                    await worker_task
                except asyncio.CancelledError:
                    pass
                logger.info("embedded_evaluation_worker_stopped")
            await close_db()
            logger.info("application_stopped")

    application = FastAPI(
        title=app_settings.APP_NAME,
        description=app_settings.APP_DESCRIPTION,
        version=app_settings.APP_VERSION,
        debug=app_settings.DEBUG,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(application)

    if settings is not None:
        application.dependency_overrides[get_settings] = lambda: app_settings

    @application.get(
        "/",
        response_model=WelcomeResponse,
        status_code=status.HTTP_200_OK,
        tags=["Root"],
        summary="API metadata",
        description="Returns basic service information and documentation URLs.",
    )
    async def root(
        current_settings: Settings = Depends(get_settings),
    ) -> WelcomeResponse:
        return WelcomeResponse(
            service=current_settings.APP_NAME,
            version=current_settings.APP_VERSION,
            status="running",
            environment=current_settings.APP_ENV,
            docs_url="/docs",
            openapi_url="/openapi.json",
        )

    @application.get(
        "/health",
        response_model=HealthResponse,
        status_code=status.HTTP_200_OK,
        tags=["Health"],
        operation_id="root_health_check",
        summary="Liveness check",
        description="Returns HTTP 200 when the API process is running.",
    )
    async def root_health(
        current_settings: Settings = Depends(get_settings),
    ) -> HealthResponse:
        return build_health_response(current_settings)

    @application.get(
        "/ready",
        response_model=ReadinessResponse,
        responses={
            status.HTTP_200_OK: {"model": ReadinessResponse},
            status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse},
        },
        tags=["Health"],
        operation_id="root_readiness_check",
        summary="Readiness check",
        description="Verifies PostgreSQL connectivity before accepting traffic.",
    )
    async def root_ready(
        engine: AsyncEngine | None = Depends(get_engine),
    ) -> JSONResponse:
        http_status, payload = await build_readiness_response(engine)
        return JSONResponse(
            status_code=http_status,
            content=payload.model_dump(exclude_none=True),
        )

    application.include_router(api_router, prefix=app_settings.API_V1_PREFIX)

    return application


app = create_app()
