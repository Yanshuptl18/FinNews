"""Registry for financial data ingestion providers."""

from __future__ import annotations

from app.core.config import Settings
from app.ingestion.base import BaseProvider
from app.ingestion.providers.fred import FredProvider
from app.ingestion.providers.gdelt import GdeltProvider
from app.ingestion.providers.rss import RssProvider
from app.ingestion.providers.sec_edgar import SecEdgarProvider
from app.ingestion.providers.world_bank import WorldBankProvider


class ProviderRegistry:
    """In-memory catalog allowing new providers to be registered cleanly."""

    def __init__(self) -> None:
        self._providers: dict[str, BaseProvider] = {}

    def register(self, provider: BaseProvider) -> None:
        self._providers[provider.name] = provider

    def get(self, name: str) -> BaseProvider | None:
        return self._providers.get(name.strip().lower())

    def all(self) -> list[BaseProvider]:
        return list(self._providers.values())

    def names(self) -> list[str]:
        return list(self._providers.keys())

    def close_all(self) -> None:
        for provider in self._providers.values():
            provider.close()


def build_default_registry(settings: Settings) -> ProviderRegistry:
    """Construct the default Phase 2 provider registry from typed settings."""
    registry = ProviderRegistry()
    registry.register(
        GdeltProvider(
            default_queries=settings.gdelt_query_list,
            timespan=settings.gdelt_timespan,
            timeout_seconds=settings.ingestion_timeout_seconds,
            max_retries=settings.ingestion_max_retries,
        )
    )
    registry.register(
        RssProvider(
            feed_urls=settings.rss_feed_list,
            user_agent=settings.sec_edgar_user_agent,
            timeout_seconds=settings.ingestion_timeout_seconds,
            max_retries=settings.ingestion_max_retries,
        )
    )
    registry.register(
        SecEdgarProvider(
            user_agent=settings.sec_edgar_user_agent,
            default_ciks=settings.sec_edgar_cik_list,
            form_types=settings.sec_edgar_form_list,
            timeout_seconds=settings.ingestion_timeout_seconds,
            max_retries=settings.ingestion_max_retries,
        )
    )
    registry.register(
        WorldBankProvider(
            indicators=settings.world_bank_indicator_list,
            countries=settings.world_bank_country_list,
            timeout_seconds=settings.ingestion_timeout_seconds,
            max_retries=settings.ingestion_max_retries,
        )
    )
    registry.register(
        FredProvider(
            api_key=settings.fred_api_key,
            default_series_ids=settings.fred_series_list,
            timeout_seconds=settings.ingestion_timeout_seconds,
            max_retries=settings.ingestion_max_retries,
        )
    )
    return registry
