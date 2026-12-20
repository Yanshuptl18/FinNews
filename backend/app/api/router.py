"""Top-level API v1 router aggregator."""

from fastapi import APIRouter

from app.api.routes.economics import router as economics_router
from app.api.routes.health import router as health_router
from app.api.routes.ingestion import router as ingestion_router
from app.api.routes.news import router as news_router
from app.api.routes.sources import router as sources_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(sources_router)
api_router.include_router(ingestion_router)
api_router.include_router(news_router)
api_router.include_router(economics_router)
