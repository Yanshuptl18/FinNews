"""FastAPI application factory and entrypoint for FinNews."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.rate_limit import RateLimitMiddleware
from app.db.session import dispose_engine
from app.schemas.health import RootResponse

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage startup logging and clean shutdown of pooled resources."""
    settings = get_settings()
    logger.info("Starting %s %s (%s)", settings.app_name, settings.app_version, settings.app_env)
    yield
    dispose_engine()
    logger.info("Stopped %s", settings.app_name)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Instantiate and configure the FastAPI application."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level, json_format=cfg.is_production)

    application = FastAPI(
        title=f"{cfg.app_name} API",
        version=cfg.app_version,
        description=(
            "Public, zero-budget financial intelligence and AI research platform API. "
            "No authentication or user accounts are required."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    register_exception_handlers(application)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    application.add_middleware(
        RateLimitMiddleware,
        enabled=cfg.rate_limit_enabled,
        requests_per_minute=cfg.rate_limit_requests_per_minute,
        trusted_proxy_count=cfg.trusted_proxy_count,
        exempt_paths={f"{cfg.api_v1_prefix}/health/live"},
    )

    application.include_router(api_router, prefix=cfg.api_v1_prefix)

    @application.get("/", response_model=RootResponse, tags=["Meta"], summary="API root")
    def root() -> RootResponse:
        return RootResponse(
            service=f"{cfg.app_name} API",
            version=cfg.app_version,
            environment=cfg.app_env,
            docs="/docs",
            health=f"{cfg.api_v1_prefix}/health",
        )

    return application


app = create_app()
