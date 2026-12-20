"""Abstract provider interface shared by all FinNews data connectors."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.ingestion.schemas import FetchRequest, FetchResult, SourceDefinition


class BaseProvider(ABC):
    """Contract every financial data source connector must implement."""

    @property
    @abstractmethod
    def source_definition(self) -> SourceDefinition:
        """Return static provider metadata used to register the source."""

    @property
    def name(self) -> str:
        """Convenience accessor for the unique provider identifier."""
        return self.source_definition.name

    def is_configured(self) -> tuple[bool, str | None]:
        """Return (configured, reason_if_unavailable)."""
        return True, None

    @abstractmethod
    def fetch(self, request: FetchRequest) -> FetchResult:
        """Fetch, parse, and normalize records without writing to the database."""

    def close(self) -> None:
        """Release any held HTTP clients or resources."""
        return None
