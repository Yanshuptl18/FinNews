"""Zero-cost scheduling metadata and in-process concurrency guard."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager

INGESTION_SCHEDULE_INFO = {
    "strategy": "github_actions_cron",
    "cron_enabled": False,
    "requires_redis": False,
    "requires_paid_workers": False,
    "workflow_file": ".github/workflows/ingest.yml",
    "recommended_schedule_utc": {
        "rss": "06:00 UTC daily (0 6 * * *)",
        "sec_edgar": "06:00 UTC daily (0 6 * * *)",
        "gdelt": "06:00 UTC daily via GitHub Actions (0 6 * * *)",
        "world_bank": "06:30 UTC Mondays weekly (30 6 * * 1)",
        "fred": "Only when optional FRED_API_KEY secret is configured",
    },
    "notes": (
        "Cron remains disabled until DATABASE_URL and SEC_EDGAR_USER_AGENT secrets are configured "
        "in GitHub Actions and a manual workflow_dispatch run is verified. Private repositories "
        "use GitHub Free's 2,000 monthly minutes (public repositories are unmetered)."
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
