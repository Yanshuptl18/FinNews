"""Reusable, idempotent ingestion orchestration service."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ingestion.base import BaseProvider
from app.ingestion.deduplication import deduplicate_batch
from app.ingestion.errors import ProviderConfigError
from app.ingestion.registry import ProviderRegistry
from app.ingestion.schemas import (
    FetchRequest,
    FetchResult,
    IngestionRunResult,
    IngestionStatus,
    NormalizedEconomicSeries,
)
from app.models.data_source import DataSource
from app.models.document import Document
from app.models.economic import EconomicObservation, EconomicSeries
from app.models.ingestion_run import IngestionRun

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class IngestionService:
    """Coordinates provider fetching, normalization, deduplication, and persistence."""

    def __init__(self, session: Session | None, registry: ProviderRegistry) -> None:
        self._session = session
        self._registry = registry

    def ensure_source_record(self, provider: BaseProvider) -> DataSource:
        """Upsert a DataSource record matching a provider's static definition."""
        if self._session is None:
            raise RuntimeError("Database session is required for persistence.")
        definition = provider.source_definition
        source = self._session.scalar(
            select(DataSource).where(DataSource.name == definition.name)
        )
        if source is None:
            source = DataSource(
                name=definition.name,
                provider_type=definition.provider_type,
                base_url=definition.base_url,
                description=definition.description,
                is_enabled=True,
                polling_interval_minutes=definition.polling_interval_minutes,
            )
            self._session.add(source)
            self._session.flush()
        else:
            source.provider_type = definition.provider_type
            source.base_url = definition.base_url
            source.description = definition.description
            source.polling_interval_minutes = definition.polling_interval_minutes
        return source

    def run_provider(
        self,
        provider: BaseProvider,
        request: FetchRequest,
        *,
        dry_run: bool = False,
    ) -> IngestionRunResult:
        """Execute ingestion for a single provider with full audit tracking."""
        definition = provider.source_definition
        configured, reason = provider.is_configured()
        if not configured:
            return IngestionRunResult(
                source_name=definition.name,
                provider_type=definition.provider_type,
                status="failed",
                run_id=None,
                dry_run=dry_run,
                error_message=reason or f"Provider '{definition.name}' is not configured.",
                warnings=[reason] if reason else [],
            )

        if dry_run or self._session is None:
            return self._run_dry(provider, request)

        session = self._session
        now = _utc_now()
        source = self.ensure_source_record(provider)
        if not source.is_enabled:
            return IngestionRunResult(
                source_name=source.name,
                provider_type=source.provider_type,
                status="completed",
                run_id=None,
                dry_run=False,
                warnings=[f"Source '{source.name}' is disabled; skipped."],
            )

        source.last_attempt_at = now
        run = IngestionRun(
            source_id=source.id,
            status="running",
            started_at=now,
            execution_metadata={
                "queries": list(request.queries),
                "max_records": request.max_records,
            },
        )
        session.add(run)
        session.commit()
        session.refresh(run)

        try:
            fetch_result = provider.fetch(request)
            inserted, updated, skipped, failed = self._persist_fetch_result(source, fetch_result)
            total_failed = fetch_result.records_failed + failed
            final_status: IngestionStatus
            if total_failed > 0 or fetch_result.warnings:
                final_status = (
                    "partially_completed" if (inserted + updated + skipped) > 0 else "failed"
                )
            else:
                final_status = "completed"

            run.status = final_status
            run.completed_at = _utc_now()
            run.records_discovered = fetch_result.records_discovered
            run.records_inserted = inserted
            run.records_updated = updated
            run.records_skipped = skipped
            run.records_failed = total_failed
            run.error_message = "; ".join(fetch_result.warnings) if fetch_result.warnings else None
            run.execution_metadata = {
                **run.execution_metadata,
                **fetch_result.metadata,
                "warning_count": len(fetch_result.warnings),
            }
            if final_status in ("completed", "partially_completed"):
                source.last_success_at = run.completed_at
            session.commit()

            return IngestionRunResult(
                source_name=source.name,
                provider_type=source.provider_type,
                status=final_status,
                run_id=run.id,
                dry_run=False,
                records_discovered=fetch_result.records_discovered,
                records_inserted=inserted,
                records_updated=updated,
                records_skipped=skipped,
                records_failed=total_failed,
                error_message=run.error_message,
                warnings=fetch_result.warnings,
                metadata=run.execution_metadata,
            )
        except ProviderConfigError as exc:
            session.rollback()
            return self._mark_run_failed(run.id, source.name, source.provider_type, str(exc))
        except Exception as exc:
            session.rollback()
            logger.exception("Ingestion failed for provider '%s'", source.name)
            return self._mark_run_failed(run.id, source.name, source.provider_type, str(exc))

    def run_all(
        self,
        request: FetchRequest,
        *,
        provider_name: str | None = None,
        dry_run: bool = False,
    ) -> list[IngestionRunResult]:
        """Run one selected provider or all registered providers with fault isolation."""
        if provider_name and provider_name.lower() != "all":
            provider = self._registry.get(provider_name)
            if provider is None:
                available = ", ".join(self._registry.names())
                raise ValueError(
                    f"Unknown provider '{provider_name}'. Available providers: {available}."
                )
            providers = [provider]
        else:
            providers = self._registry.all()

        results: list[IngestionRunResult] = []
        for provider in providers:
            # Never let a single provider failure block the rest of the run.
            try:
                results.append(self.run_provider(provider, request, dry_run=dry_run))
            except Exception as exc:
                logger.exception("Unexpected error running provider '%s'", provider.name)
                results.append(
                    IngestionRunResult(
                        source_name=provider.name,
                        provider_type=provider.source_definition.provider_type,
                        status="failed",
                        run_id=None,
                        dry_run=dry_run,
                        error_message=str(exc),
                    )
                )
        return results

    def _run_dry(self, provider: BaseProvider, request: FetchRequest) -> IngestionRunResult:
        definition = provider.source_definition
        try:
            fetch_result = provider.fetch(request)
            dedup = deduplicate_batch(fetch_result.documents)
            obs_count = sum(len(s.observations) for s in fetch_result.economic_series)
            status: IngestionStatus = (
                "partially_completed" if fetch_result.warnings else "completed"
            )
            return IngestionRunResult(
                source_name=definition.name,
                provider_type=definition.provider_type,
                status=status,
                run_id=None,
                dry_run=True,
                records_discovered=fetch_result.records_discovered,
                records_inserted=len(dedup.unique_documents) + obs_count,
                records_skipped=dedup.duplicate_count,
                records_failed=fetch_result.records_failed,
                error_message="; ".join(fetch_result.warnings) if fetch_result.warnings else None,
                warnings=fetch_result.warnings,
                metadata={
                    **fetch_result.metadata,
                    "economic_series_count": len(fetch_result.economic_series),
                },
            )
        except Exception as exc:
            return IngestionRunResult(
                source_name=definition.name,
                provider_type=definition.provider_type,
                status="failed",
                run_id=None,
                dry_run=True,
                error_message=str(exc),
            )

    def _persist_fetch_result(
        self, source: DataSource, result: FetchResult
    ) -> tuple[int, int, int, int]:
        assert self._session is not None
        session = self._session

        inserted = 0
        updated = 0
        skipped = 0
        failed = 0

        if result.documents:
            candidate_urls = [doc.canonical_url for doc in result.documents if doc.canonical_url]
            candidate_hashes = [doc.content_hash for doc in result.documents]

            existing_by_url: dict[str, Document] = {}
            if candidate_urls:
                rows = session.scalars(
                    select(Document).where(
                        Document.source_id == source.id,
                        Document.canonical_url.in_(candidate_urls),
                    )
                ).all()
                existing_by_url = {row.canonical_url: row for row in rows}

            existing_hashes: set[str] = set()
            if candidate_hashes:
                hash_rows = session.scalars(
                    select(Document.content_hash).where(
                        Document.source_id == source.id,
                        Document.content_hash.in_(candidate_hashes),
                    )
                ).all()
                existing_hashes = set(hash_rows)

            dedup = deduplicate_batch(result.documents)
            skipped += dedup.duplicate_count

            now = _utc_now()
            for item in dedup.unique_documents:
                existing_doc = existing_by_url.get(item.canonical_url)
                if existing_doc is not None:
                    if existing_doc.content_hash == item.content_hash:
                        skipped += 1
                    else:
                        existing_doc.title = item.title
                        existing_doc.description = item.description
                        existing_doc.snippet = item.snippet
                        existing_doc.publisher = item.publisher
                        existing_doc.language = item.language
                        existing_doc.published_at = item.published_at
                        existing_doc.content_hash = item.content_hash
                        existing_doc.content_completeness = item.content_completeness
                        existing_doc.permitted_content = item.permitted_content
                        existing_doc.license_metadata = item.license_metadata
                        existing_doc.extra_metadata = item.metadata
                        existing_doc.updated_at = now
                        updated += 1
                    continue

                if item.content_hash in existing_hashes:
                    skipped += 1
                    continue

                doc = Document(
                    source_id=source.id,
                    external_id=item.external_id,
                    document_type=item.document_type,
                    title=item.title,
                    description=item.description,
                    snippet=item.snippet,
                    original_url=item.original_url,
                    canonical_url=item.canonical_url,
                    publisher=item.publisher,
                    language=item.language,
                    published_at=item.published_at,
                    ingested_at=now,
                    updated_at=now,
                    content_hash=item.content_hash,
                    content_completeness=item.content_completeness,
                    permitted_content=item.permitted_content,
                    license_metadata=item.license_metadata,
                    extra_metadata=item.metadata,
                    created_at=now,
                )
                session.add(doc)
                existing_hashes.add(item.content_hash)
                inserted += 1

        for series_item in result.economic_series:
            s_ins, s_upd, s_skip = self._persist_economic_series(source, series_item)
            inserted += s_ins
            updated += s_upd
            skipped += s_skip

        session.flush()
        return inserted, updated, skipped, failed

    def _persist_economic_series(
        self, source: DataSource, item: NormalizedEconomicSeries
    ) -> tuple[int, int, int]:
        assert self._session is not None
        session = self._session
        now = _utc_now()
        inserted = 0
        updated = 0
        skipped = 0

        series = session.scalar(
            select(EconomicSeries).where(
                EconomicSeries.source_id == source.id,
                EconomicSeries.series_code == item.series_code,
                EconomicSeries.country_code == item.country_code,
            )
        )
        if series is None:
            series = EconomicSeries(
                source_id=source.id,
                series_code=item.series_code,
                name=item.name,
                description=item.description,
                country_code=item.country_code,
                unit=item.unit,
                frequency=item.frequency,
                extra_metadata=item.metadata,
                created_at=now,
                updated_at=now,
            )
            session.add(series)
            session.flush()
        else:
            series.name = item.name
            series.description = item.description or series.description
            series.unit = item.unit or series.unit
            series.frequency = item.frequency or series.frequency
            series.extra_metadata = {**series.extra_metadata, **item.metadata}
            series.updated_at = now

        if not item.observations:
            return inserted, updated, skipped

        obs_dates = [obs.observation_date for obs in item.observations]
        existing_obs = session.scalars(
            select(EconomicObservation).where(
                EconomicObservation.series_id == series.id,
                EconomicObservation.observation_date.in_(obs_dates),
            )
        ).all()
        by_date = {obs.observation_date: obs for obs in existing_obs}

        seen_batch_dates = set()
        for obs in item.observations:
            if obs.observation_date in seen_batch_dates:
                skipped += 1
                continue
            seen_batch_dates.add(obs.observation_date)

            existing = by_date.get(obs.observation_date)
            if existing is not None:
                if existing.value == obs.value and existing.unit == obs.unit:
                    skipped += 1
                else:
                    existing.value = obs.value
                    existing.unit = obs.unit
                    existing.retrieved_at = now
                    existing.extra_metadata = obs.metadata
                    updated += 1
                continue

            session.add(
                EconomicObservation(
                    series_id=series.id,
                    observation_date=obs.observation_date,
                    value=obs.value,
                    unit=obs.unit,
                    retrieved_at=now,
                    extra_metadata=obs.metadata,
                )
            )
            inserted += 1

        return inserted, updated, skipped

    def _mark_run_failed(
        self,
        run_id: int,
        source_name: str,
        provider_type: str,
        error_message: str,
    ) -> IngestionRunResult:
        assert self._session is not None
        run = self._session.get(IngestionRun, run_id)
        if run is not None:
            run.status = "failed"
            run.completed_at = _utc_now()
            run.error_message = error_message[:2000]
            self._session.commit()
        return IngestionRunResult(
            source_name=source_name,
            provider_type=provider_type,
            status="failed",
            run_id=run_id,
            dry_run=False,
            error_message=error_message[:2000],
        )


def serialize_run_result(result: IngestionRunResult) -> dict[str, Any]:
    """Convert an IngestionRunResult dataclass into a JSON-serializable dict."""
    return {
        "source_name": result.source_name,
        "provider_type": result.provider_type,
        "status": result.status,
        "run_id": result.run_id,
        "dry_run": result.dry_run,
        "records_discovered": result.records_discovered,
        "records_inserted": result.records_inserted,
        "records_updated": result.records_updated,
        "records_skipped": result.records_skipped,
        "records_failed": result.records_failed,
        "error_message": result.error_message,
        "warnings": result.warnings,
        "metadata": result.metadata,
    }
