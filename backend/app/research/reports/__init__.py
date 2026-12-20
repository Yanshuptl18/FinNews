"""Module F: Automated structured JSON research report engine."""

from app.research.reports.service import (
    ReportType,
    build_report_payload,
    get_persisted_report,
    list_persisted_reports,
    persist_report,
)

__all__ = [
    "ReportType",
    "build_report_payload",
    "get_persisted_report",
    "list_persisted_reports",
    "persist_report",
]
