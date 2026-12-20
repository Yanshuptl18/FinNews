"""Thread-safe observability metrics for Phase 6 cloud LLM generation."""

from __future__ import annotations

import threading
from collections import Counter


class LLMObservabilityMetrics:
    """Tracks requests, measured tokens, cache hits, citations, and latency (no query logs)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.total_requests: int = 0
        self.successful_generations: int = 0
        self.failed_generations: int = 0
        self.cache_hits: int = 0
        self.cache_misses: int = 0
        self.quota_exhaustion_events: int = 0
        self.rate_limit_errors: int = 0
        self.invalid_structured_outputs: int = 0
        self.citation_validation_failures: int = 0
        self.unsupported_claims_flagged: int = 0
        self.measured_input_tokens: int = 0
        self.measured_output_tokens: int = 0
        self._gen_latency_sum_ms: float = 0.0
        self._gen_latency_count: int = 0
        self._e2e_latency_sum_ms: float = 0.0
        self._e2e_latency_count: int = 0
        self.sufficiency_counts: Counter[str] = Counter()

    def record_request(self, sufficiency_status: str, e2e_latency_ms: float) -> None:
        with self._lock:
            self.total_requests += 1
            self.sufficiency_counts[sufficiency_status] += 1
            self._e2e_latency_sum_ms += e2e_latency_ms
            self._e2e_latency_count += 1

    def record_cache(self, *, hit: bool) -> None:
        with self._lock:
            if hit:
                self.cache_hits += 1
            else:
                self.cache_misses += 1

    def record_generation_success(
        self,
        *,
        latency_ms: float,
        input_tokens: int | None,
        output_tokens: int | None,
        unsupported_claims: int,
        citation_failures: int,
    ) -> None:
        with self._lock:
            self.successful_generations += 1
            self._gen_latency_sum_ms += latency_ms
            self._gen_latency_count += 1
            if input_tokens is not None:
                self.measured_input_tokens += input_tokens
            if output_tokens is not None:
                self.measured_output_tokens += output_tokens
            self.unsupported_claims_flagged += unsupported_claims
            self.citation_validation_failures += citation_failures

    def record_generation_failure(self, category: str) -> None:
        with self._lock:
            self.failed_generations += 1
            if category in (
                "daily_quota_exhausted",
                "token_quota_exhausted",
                "local_quota_exhausted",
            ):
                self.quota_exhaustion_events += 1
            if category == "rate_limit_exhausted":
                self.rate_limit_errors += 1
            if category == "invalid_output":
                self.invalid_structured_outputs += 1

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            avg_gen = (
                round(self._gen_latency_sum_ms / self._gen_latency_count, 2)
                if self._gen_latency_count
                else 0.0
            )
            avg_e2e = (
                round(self._e2e_latency_sum_ms / self._e2e_latency_count, 2)
                if self._e2e_latency_count
                else 0.0
            )
            total_cache = self.cache_hits + self.cache_misses
            hit_rate = round(self.cache_hits / total_cache, 4) if total_cache else 0.0
            return {
                "total_requests": self.total_requests,
                "successful_generations": self.successful_generations,
                "failed_generations": self.failed_generations,
                "cache_hits": self.cache_hits,
                "cache_misses": self.cache_misses,
                "cache_hit_rate": hit_rate,
                "quota_exhaustion_events": self.quota_exhaustion_events,
                "rate_limit_errors": self.rate_limit_errors,
                "invalid_structured_outputs": self.invalid_structured_outputs,
                "citation_validation_failures": self.citation_validation_failures,
                "unsupported_claims_flagged": self.unsupported_claims_flagged,
                "measured_input_tokens": self.measured_input_tokens,
                "measured_output_tokens": self.measured_output_tokens,
                "avg_generation_latency_ms": avg_gen,
                "avg_end_to_end_latency_ms": avg_e2e,
                "sufficiency_distribution": dict(self.sufficiency_counts),
            }


global_llm_metrics = LLMObservabilityMetrics()
