"""Top-level API v1 router aggregator."""

from fastapi import APIRouter

from app.api.routes.assistant import router as assistant_router
from app.api.routes.benchmark import router as benchmark_router
from app.api.routes.companies import router as companies_router
from app.api.routes.economics import router as economics_router
from app.api.routes.events import router as events_router
from app.api.routes.health import router as health_router
from app.api.routes.ingestion import router as ingestion_router
from app.api.routes.intelligence import router as intelligence_router
from app.api.routes.knowledge import router as knowledge_router
from app.api.routes.news import router as news_router
from app.api.routes.rag import router as rag_router
from app.api.routes.rag_eval import router as rag_eval_router
from app.api.routes.research import router as research_router
from app.api.routes.sources import router as sources_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(sources_router)
api_router.include_router(ingestion_router)
api_router.include_router(news_router)
api_router.include_router(economics_router)
api_router.include_router(companies_router)
api_router.include_router(events_router)
api_router.include_router(intelligence_router)
api_router.include_router(knowledge_router)
api_router.include_router(rag_router)
api_router.include_router(rag_eval_router)
api_router.include_router(assistant_router)
api_router.include_router(research_router)
api_router.include_router(benchmark_router)
