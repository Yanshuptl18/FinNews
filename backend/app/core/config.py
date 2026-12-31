"""Typed application settings loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the FinNews FastAPI backend."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "FinNews"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_version: str = "0.7.0"
    app_phase: str = "phase-7-research-engine"
    debug: bool = False
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"

    # Comma-separated browser origins permitted by CORS.
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Public API abuse protection (no login / no user accounts).
    rate_limit_enabled: bool = True
    rate_limit_requests_per_minute: int = Field(default=60, ge=1, le=10000)
    ingestion_trigger_rate_limit_per_minute: int = Field(default=3, ge=1, le=60)
    trusted_proxy_count: int = Field(default=0, ge=0, le=5)

    # PostgreSQL + pgvector connection string.
    database_url: str = "postgresql+psycopg://finnews:finnews@localhost:5432/finnews"
    database_pool_size: int = Field(default=5, ge=1, le=50)
    database_max_overflow: int = Field(default=5, ge=0, le=50)
    database_connect_timeout_seconds: int = Field(default=5, ge=1, le=60)

    # Planned cloud LLM settings (Phase 6 — cloud APIs only, no Ollama).
    llm_provider: Literal["gemini"] = "gemini"
    gemini_api_key: str = ""
    gemini_generation_model: str = "gemini-3.5-flash-lite"
    llm_temperature: float = Field(default=0.1, ge=0.0, le=1.0)
    llm_max_output_tokens: int = Field(default=1200, ge=128, le=8192)
    llm_request_timeout_seconds: float = Field(default=30.0, ge=2.0, le=120.0)
    llm_max_retries: int = Field(default=2, ge=0, le=5)
    llm_max_context_tokens: int = Field(default=6000, ge=500, le=32000)
    llm_max_requests_per_minute: int = Field(default=10, ge=1, le=200)
    llm_max_requests_per_day: int = Field(default=200, ge=1, le=10000)
    llm_cooldown_seconds: int = Field(default=60, ge=5, le=3600)
    llm_cache_ttl_seconds: int = Field(default=1800, ge=0, le=86400)
    llm_cache_max_entries: int = Field(default=256, ge=1, le=5000)
    assistant_rate_limit_per_minute: int = Field(default=10, ge=1, le=120)
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_embedding_dimensions: int = Field(default=768, ge=128, le=3072)
    groq_api_key: str = ""
    groq_model: str = ""

    # Financial data ingestion settings (Phase 2).
    ingestion_timeout_seconds: float = Field(default=20.0, ge=2.0, le=120.0)
    ingestion_max_retries: int = Field(default=3, ge=0, le=6)
    ingestion_default_max_records: int = Field(default=25, ge=1, le=250)

    # GDELT DOC API v2 search queries (comma-separated, broad multi-market defaults).
    gdelt_default_queries: str = (
        "global financial markets earnings,central bank interest rates inflation"
    )
    gdelt_timespan: str = "24h"

    # Public RSS/Atom feeds (comma-separated URLs — verified-permitted official sources only).
    rss_default_feeds: str = (
        "https://www.sebi.gov.in/sebirss.xml,"
        "https://rbi.org.in/pressreleases_rss.xml,"
        "https://rbi.org.in/notifications_rss.xml,"
        "https://rbi.org.in/speeches_rss.xml,"
        "https://www.federalreserve.gov/feeds/press_all.xml,"
        "https://www.federalreserve.gov/feeds/speeches.xml,"
        "https://www.sec.gov/news/pressreleases.rss,"
        "https://www.sec.gov/rss/litigation/litreleases.xml,"
        "https://www.sec.gov/news/speeches.rss,"
        "https://www.ecb.europa.eu/rss/press.html,"
        "https://www.bankofengland.co.uk/rss/news,"
        "https://www.bankofengland.co.uk/rss/speeches,"
        "https://www.bankofengland.co.uk/rss/publications,"
        "https://www.bis.org/doclist/all_pressrels.rss,"
        "https://www.bis.org/doclist/cbspeeches.rss"
    )

    # SEC EDGAR fair-access settings (descriptive User-Agent required, <=10 req/s).
    # 12 verified issuers spanning mega-cap tech, US banks, healthcare & Indian ADRs:
    # AAPL, MSFT, GOOGL, NVDA, AMZN, META, JPM, BAC, JNJ, INFY, HDB, WIT.
    sec_edgar_user_agent: str = "FinNewsResearch/0.2 (contact@example.com)"
    sec_edgar_default_ciks: str = (
        "0000320193,0000789019,0001652044,0001045810,0001018724,0001326801,"
        "0000019617,0000070858,0000200406,0001067491,0001144967,0001123799"
    )
    sec_edgar_form_types: str = "10-K,10-Q,8-K,20-F,6-K"

    # World Bank Open Data indicator codes and country codes.
    world_bank_indicators: str = "NY.GDP.MKTP.KD.ZG,FP.CPI.TOTL.ZG,SL.UEM.TOTL.ZS"
    world_bank_countries: str = "WLD,USA,IND,GBR,JPN,DEU"

    # FRED API (optional free key — https://fred.stlouisfed.org/docs/api/api_key.html).
    fred_api_key: str = ""
    fred_series_ids: str = "CPIAUCSL,UNRATE,FEDFUNDS,GDP"

    # Financial intelligence processing settings (Phase 3 — no LLM API required).
    intelligence_processing_version: str = "phase3-v1"
    intelligence_default_batch_size: int = Field(default=25, ge=1, le=200)
    intelligence_process_rate_limit_per_minute: int = Field(default=5, ge=1, le=60)
    sentiment_backend: Literal["lexicon", "finbert"] = "lexicon"
    event_cluster_window_hours: int = Field(default=72, ge=1, le=720)
    event_cluster_similarity_threshold: float = Field(default=0.35, ge=0.1, le=1.0)
    sec_tickers_cache_path: str = ".cache/sec_company_tickers.json"
    sec_tickers_cache_ttl_hours: int = Field(default=168, ge=1, le=720)

    # Knowledge base, embeddings, and hybrid retrieval settings (Phase 4 — no LLM generation).
    embedding_provider: Literal["gemini"] = "gemini"
    embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = Field(default=768, ge=128, le=3072)
    embedding_batch_size: int = Field(default=16, ge=1, le=100)
    embedding_max_retries: int = Field(default=3, ge=0, le=6)
    embedding_timeout_seconds: float = Field(default=30.0, ge=2.0, le=120.0)
    embedding_requests_per_second: float = Field(default=1.0, gt=0.0, le=20.0)

    chunking_version: str = "chunk-v1"
    chunk_target_tokens: int = Field(default=400, ge=50, le=1500)
    chunk_overlap_tokens: int = Field(default=50, ge=0, le=400)
    chunk_max_tokens: int = Field(default=500, ge=60, le=2000)

    bm25_k1: float = Field(default=1.5, gt=0.0, le=5.0)
    bm25_b: float = Field(default=0.75, ge=0.0, le=1.0)
    rrf_k: int = Field(default=60, ge=1, le=500)
    rrf_dense_weight: float = Field(default=1.0, gt=0.0, le=5.0)
    rrf_sparse_weight: float = Field(default=1.0, gt=0.0, le=5.0)
    # Promoted True after Phase 24 Stage A Run 7 proved Pareto dominance (0.9322 vs 0.9188,
    # 0.0000 regression across all 6 categories, +0.0775 on semantic_paraphrase).
    rrf_dynamic_enabled: bool = True

    knowledge_index_rate_limit_per_minute: int = Field(default=3, ge=1, le=60)
    retrieval_rate_limit_per_minute: int = Field(default=30, ge=1, le=300)

    # Advanced RAG, evidence selection, and citation verification (Phase 5 — no LLM answers).
    rag_rate_limit_per_minute: int = Field(default=20, ge=1, le=200)
    rag_max_subqueries: int = Field(default=4, ge=1, le=8)
    rag_default_evidence_limit: int = Field(default=8, ge=1, le=25)
    rag_recent_days: int = Field(default=14, ge=1, le=90)

    # Advanced financial research engine settings (Phase 7 — reuses Phase 5 & Phase 6).
    research_rate_limit_per_minute: int = Field(default=15, ge=1, le=120)
    research_max_compare_companies: int = Field(default=4, ge=2, le=5)
    research_max_report_bytes: int = Field(default=256_000, ge=16_384, le=1_000_000)
    research_max_documents_per_analysis: int = Field(default=50, ge=5, le=200)
    research_max_reports_stored: int = Field(default=500, ge=10, le=5000)

    # Phase 15 — Public manual refresh (global atomic DB limit) & retention lifecycle.
    manual_refresh_global_limit_per_hour: int = Field(default=5, ge=1, le=20)
    manual_refresh_per_ip_limit_per_hour: int = Field(default=5, ge=1, le=20)
    manual_refresh_lock_timeout_minutes: int = Field(default=15, ge=1, le=120)
    github_dispatch_token: str = ""
    github_repo_slug: str = "Yanshuptl18/FinNews"
    github_ingest_workflow: str = "ingest.yml"
    retention_news_days: int = Field(default=90, ge=1, le=3650)
    retention_sec_days: int = Field(default=730, ge=30, le=3650)
    retention_events_days: int = Field(default=180, ge=1, le=3650)
    retention_ingestion_runs_days: int = Field(default=30, ge=1, le=365)
    retention_batch_size: int = Field(default=100, ge=1, le=500)
    # Neon Free tier storage ceiling is 512 MB (536,870,912 bytes).
    storage_limit_bytes: int = Field(default=536_870_912, ge=1_048_576)

    # Phase 18 — Cloud sentiment benchmark coordinator (Render dispatches GH Actions).
    benchmark_trigger_secret: str = ""
    github_benchmark_workflow: str = "sentiment-benchmark.yml"
    benchmark_rate_limit_per_minute: int = Field(default=4, ge=1, le=30)
    benchmark_lock_timeout_minutes: int = Field(default=45, ge=5, le=180)
    benchmark_gemini_models: str = "gemini-3.5-flash-lite,gemini-3.8-flash,gemini-4-hydrogen"

    @staticmethod
    def _split_csv(value: str) -> list[str]:
        return [item.strip() for item in value.split(",") if item.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        """Return parsed, non-empty CORS origins."""
        return self._split_csv(self.cors_origins)

    @property
    def gdelt_query_list(self) -> list[str]:
        """Return configured GDELT default search queries."""
        return self._split_csv(self.gdelt_default_queries)

    @property
    def rss_feed_list(self) -> list[str]:
        """Return configured RSS/Atom feed URLs."""
        return self._split_csv(self.rss_default_feeds)

    @property
    def sec_edgar_cik_list(self) -> list[str]:
        """Return configured SEC EDGAR CIKs."""
        return self._split_csv(self.sec_edgar_default_ciks)

    @property
    def sec_edgar_form_list(self) -> list[str]:
        """Return configured SEC EDGAR filing form types."""
        return [form.upper() for form in self._split_csv(self.sec_edgar_form_types)]

    @property
    def world_bank_indicator_list(self) -> list[str]:
        """Return configured World Bank indicator codes."""
        return self._split_csv(self.world_bank_indicators)

    @property
    def world_bank_country_list(self) -> list[str]:
        """Return configured World Bank country codes."""
        return [code.upper() for code in self._split_csv(self.world_bank_countries)]

    @property
    def fred_series_list(self) -> list[str]:
        """Return configured FRED series IDs."""
        return [series.upper() for series in self._split_csv(self.fred_series_ids)]

    @property
    def normalized_database_url(self) -> str:
        """Ensure PostgreSQL URLs use the installed psycopg v3 driver."""
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    @property
    def is_production(self) -> bool:
        """Return True when running in production mode."""
        return self.app_env == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
