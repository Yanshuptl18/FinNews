"""Zero-cost scheduling metadata and in-process concurrency guard."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager

INGESTION_SCHEDULE_INFO = {
    "strategy": "github_actions_cron",
    "requires_redis": False,
    "requires_paid_workers": False,
    "workflow_file": ".github/workflows/ingest.yml",
    "notes": (
        "Scheduled ingestion uses GitHub Actions cron on public repositories (unmetered free "
        "minutes). Cron trigger is commented out until database URL and secrets are configured."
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
