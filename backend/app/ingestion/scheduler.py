"""Zero-cost scheduling metadata and in-process concurrency guard."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager

INGESTION_SCHEDULE_INFO = {
    "strategy": "github_actions_cron",
    "cron_enabled": True,
    "requires_redis": False,
    "requires_paid_workers": False,
    "workflow_file": ".github/workflows/ingest.yml",
    "recommended_schedule_utc": {
        "rss": "02:30 UTC daily / 08:00 IST (30 2 * * *)",
        "sec_edgar": "02:30 UTC daily / 08:00 IST (30 2 * * *)",
        "gdelt": "02:30 UTC daily via GitHub Actions (30 2 * * *)",
        "cleanup": "02:30 UTC daily after ingestion (30 2 * * *)",
        "world_bank": "03:00 UTC Mondays weekly / 08:30 IST (0 3 * * 1)",
        "fred": "Only when optional FRED_API_KEY secret is configured",
    },
    "notes": (
        "Automated incremental ingestion runs daily at 02:30 UTC (08:00 IST) with daily "
        "retention cleanup and weekly Monday 03:00 UTC macroeconomic refresh. Private "
        "repositories use GitHub Free's 2,000 monthly minutes."
    ),
}


class IngestionLock:
    """Prevents overlapping manual ingestion triggers within the same backend process."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._active = False

    def is_running(self) -> bool:
        with self._lock:
            return self._active

    def acquire(self) -> bool:
        with self._lock:
            if self._active:
                return False
            self._active = True
            return True

    def release(self) -> None:
        with self._lock:
            self._active = False

    @contextmanager
    def try_acquire(self) -> Iterator[bool]:
        acquired = self.acquire()
        try:
            yield acquired
        finally:
            if acquired:
                self.release()


global_ingestion_lock = IngestionLock()
