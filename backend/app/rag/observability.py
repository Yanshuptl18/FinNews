"""Lightweight stage-latency and counter observability (no sensitive query logging)."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field


@dataclass
class StageTimings:
    """Per-stage latency breakdown in milliseconds for a single RAG execution."""

    query_preparation_ms: float = 0.0
    dense_retrieval_ms: float = 0.0
    sparse_retrieval_ms: float = 0.0
    fusion_ms: float = 0.0
    reranking_ms: float = 0.0
    evidence_selection_ms: float = 0.0
    citation_validation_ms: float = 0.0
    contradiction_detection_ms: float = 0.0
    total_ms: float = 0.0
    extra: dict[str, float] = field(default_factory=dict)


class RagMetricsCollector:
    """Thread-safe in-process counters avoiding Redis/external paid monitoring."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.total_requests: int = 0
        self.degraded_requests: int = 0
        self.error_count: int = 0
        self.last_total_ms: float = 0.0
        self.last_candidate_count: int = 0
        self.last_selected_count: int = 0

    def record(
        self,
        *,
        total_ms: float,
        candidate_count: int,
        selected_count: int,
        degraded: bool,
        errored: bool = False,
    ) -> None:
        with self._lock:
            self.total_requests += 1
            if degraded:
                self.degraded_requests += 1
            if errored:
                self.error_count += 1
            self.last_total_ms = round(total_ms, 2)
            self.last_candidate_count = candidate_count
            self.last_selected_count = selected_count

    def snapshot(self) -> dict[str, int | float]:
        with self._lock:
            return {
                "total_requests": self.total_requests,
                "degraded_requests": self.degraded_requests,
                "error_count": self.error_count,
                "last_total_ms": self.last_total_ms,
                "last_candidate_count": self.last_candidate_count,
                "last_selected_count": self.last_selected_count,
            }


global_rag_metrics = RagMetricsCollector()
