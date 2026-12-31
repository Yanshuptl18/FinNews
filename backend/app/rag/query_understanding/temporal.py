"""Deterministic temporal expression parser for financial research queries."""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

_ISO_DATE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
_SINCE_RE = re.compile(r"\b(?:since|after|from)\s+(20\d{2}-\d{2}-\d{2})\b", re.IGNORECASE)
_UNTIL_RE = re.compile(r"\b(?:until|before|to)\s+(20\d{2}-\d{2}-\d{2})\b", re.IGNORECASE)
_BETWEEN_RE = re.compile(
    r"\bbetween\s+(20\d{2}-\d{2}-\d{2})\s+and\s+(20\d{2}-\d{2}-\d{2})\b", re.IGNORECASE
)
_QUARTER_YEAR_RE = re.compile(r"\b(?:Q([1-4])\s+(20\d{2})|(20\d{2})\s+Q([1-4]))\b", re.IGNORECASE)
_FY_YEAR_RE = re.compile(r"\bFY\s*(20\d{2})\b", re.IGNORECASE)
_MONTH_MAP: dict[str, int] = {
    "january": 1,
    "jan": 1,
    "february": 2,
    "feb": 2,
    "march": 3,
    "mar": 3,
    "april": 4,
    "apr": 4,
    "may": 5,
    "june": 6,
    "jun": 6,
    "july": 7,
    "jul": 7,
    "august": 8,
    "aug": 8,
    "september": 9,
    "sep": 9,
    "sept": 9,
    "october": 10,
    "oct": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
}
_MONTH_NAMES_PATTERN = (
    r"january|february|march|april|may|june|july|august|september|october|november|december"
    r"|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec"
)
_MONTH_DAY_YEAR_RE = re.compile(
    rf"\b({_MONTH_NAMES_PATTERN})\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(20\d{{2}})\b",
    re.IGNORECASE,
)
_MONTH_YEAR_RE = re.compile(
    rf"\b({_MONTH_NAMES_PATTERN}),?\s+(20\d{{2}})\b",
    re.IGNORECASE,
)
_LAST_N_DAYS_RE = re.compile(r"\b(?:last|past)\s+(\d{1,3})\s+days?\b", re.IGNORECASE)
_BARE_YEAR_RE = re.compile(r"\b(20\d{2})\b")


@dataclass(frozen=True)
class TemporalExpression:
    """Interpreted UTC date bounds alongside the policy label used."""

    since: datetime | None
    until: datetime | None
    period_label: str | None
    raw_matches: tuple[str, ...]
    # True for fiscal periods (Q1-Q4/FY) whose earnings releases publish AFTER the period ends.
    is_reporting_period: bool = False
    # True for explicit calendar month/date phrases (used for soft boost + missing-window checks).
    is_explicit_calendar_window: bool = False
    # True for soft recency words ("recent"/"recently"/"latest"): rerank boost, no hard cutoff.
    is_soft_recency: bool = False


def _start_of_day(year: int, month: int, day: int) -> datetime:
    return datetime(year, month, day, 0, 0, 0, tzinfo=UTC)


def _end_of_day(year: int, month: int, day: int) -> datetime:
    return datetime(year, month, day, 23, 59, 59, tzinfo=UTC)


def _parse_iso(day_str: str, *, end: bool) -> datetime | None:
    try:
        dt = datetime.fromisoformat(day_str)
    except ValueError:
        return None
    return (
        _end_of_day(dt.year, dt.month, dt.day) if end else _start_of_day(dt.year, dt.month, dt.day)
    )


def _quarter_bounds(year: int, quarter: int) -> tuple[datetime, datetime]:
    start_month = (quarter - 1) * 3 + 1
    end_month = start_month + 2
    last_day = calendar.monthrange(year, end_month)[1]
    return _start_of_day(year, start_month, 1), _end_of_day(year, end_month, last_day)


def parse_temporal_expression(
    query: str,
    *,
    reference_time: datetime | None = None,
    recent_days: int = 14,
) -> TemporalExpression:
    """Parse explicit dates, ranges, relative windows, and fiscal periods deterministically."""
    now = reference_time.astimezone(UTC) if reference_time else datetime.now(UTC)
    lower = query.lower()
    raw_matches: list[str] = []

    # 1. Explicit "between YYYY-MM-DD and YYYY-MM-DD".
    if match := _BETWEEN_RE.search(query):
        s_dt = _parse_iso(match.group(1), end=False)
        e_dt = _parse_iso(match.group(2), end=True)
        if s_dt and e_dt and s_dt <= e_dt:
            return TemporalExpression(
                since=s_dt,
                until=e_dt,
                period_label=f"{match.group(1)}_to_{match.group(2)}",
                raw_matches=(match.group(0),),
            )

    since: datetime | None = None
    until: datetime | None = None
    label: str | None = None

    # 2. Explicit since/after/from and until/before/to.
    if match := _SINCE_RE.search(query):
        since = _parse_iso(match.group(1), end=False)
        raw_matches.append(match.group(0))
        label = f"since_{match.group(1)}"
    if match := _UNTIL_RE.search(query):
        until = _parse_iso(match.group(1), end=True)
        raw_matches.append(match.group(0))
        label = label or f"until_{match.group(1)}"
    if since is not None or until is not None:
        return TemporalExpression(
            since=since,
            until=until,
            period_label=label,
            raw_matches=tuple(raw_matches),
        )

    # 3. Financial reporting period: Q1-Q4 YYYY / FY YYYY.
    if match := _QUARTER_YEAR_RE.search(query):
        quarter = int(match.group(1) or match.group(4))
        year = int(match.group(2) or match.group(3))
        s_dt, e_dt = _quarter_bounds(year, quarter)
        return TemporalExpression(
            since=s_dt,
            until=e_dt,
            period_label=f"Q{quarter}_{year}",
            raw_matches=(match.group(0),),
            is_reporting_period=True,
        )
    if match := _FY_YEAR_RE.search(query):
        year = int(match.group(1))
        return TemporalExpression(
            since=_start_of_day(year, 1, 1),
            until=_end_of_day(year, 12, 31),
            period_label=f"FY{year}",
            raw_matches=(match.group(0),),
            is_reporting_period=True,
        )

    # 3b. Explicit calendar month + day + year (e.g. "December 29, 2026").
    if match := _MONTH_DAY_YEAR_RE.search(query):
        month = _MONTH_MAP[match.group(1).lower()]
        day = int(match.group(2))
        year = int(match.group(3))
        max_day = calendar.monthrange(year, month)[1]
        if 1 <= day <= max_day:
            return TemporalExpression(
                since=_start_of_day(year, month, day),
                until=_end_of_day(year, month, day),
                period_label=f"on_{year}_{month:02d}_{day:02d}",
                raw_matches=(match.group(0),),
                is_explicit_calendar_window=True,
            )

    # 3c. Explicit calendar month + year (e.g. "November 2026", "January 2020").
    if match := _MONTH_YEAR_RE.search(query):
        month = _MONTH_MAP[match.group(1).lower()]
        year = int(match.group(2))
        last_day = calendar.monthrange(year, month)[1]
        return TemporalExpression(
            since=_start_of_day(year, month, 1),
            until=_end_of_day(year, month, last_day),
            period_label=f"month_{year}_{month:02d}",
            raw_matches=(match.group(0),),
            is_explicit_calendar_window=True,
        )

    # 4. Relative expressions anchored strictly to reference_time (testable).
    if match := _LAST_N_DAYS_RE.search(query):
        days = max(1, min(365, int(match.group(1))))
        return TemporalExpression(
            since=(now - timedelta(days=days)).replace(hour=0, minute=0, second=0, microsecond=0),
            until=now,
            period_label=f"last_{days}_days",
            raw_matches=(match.group(0),),
        )
    if re.search(r"\b(?:last|previous)\s+month\b", lower):
        year = now.year if now.month > 1 else now.year - 1
        month = now.month - 1 if now.month > 1 else 12
        last_day = calendar.monthrange(year, month)[1]
        return TemporalExpression(
            since=_start_of_day(year, month, 1),
            until=_end_of_day(year, month, last_day),
            period_label=f"previous_month_{year}_{month:02d}",
            raw_matches=("previous month",),
        )
    if re.search(r"\b(?:last|previous)\s+quarter\b", lower):
        cur_q = ((now.month - 1) // 3) + 1
        if cur_q == 1:
            q_year, prev_q = now.year - 1, 4
        else:
            q_year, prev_q = now.year, cur_q - 1
        s_dt, e_dt = _quarter_bounds(q_year, prev_q)
        return TemporalExpression(
            since=s_dt,
            until=e_dt,
            period_label=f"previous_quarter_Q{prev_q}_{q_year}",
            raw_matches=("previous quarter",),
        )
    if re.search(r"\b(?:last|previous)\s+year\b", lower):
        prev_y = now.year - 1
        return TemporalExpression(
            since=_start_of_day(prev_y, 1, 1),
            until=_end_of_day(prev_y, 12, 31),
            period_label=f"previous_year_{prev_y}",
            raw_matches=("previous year",),
        )
    if re.search(r"\b(?:recent|recently|latest)\b", lower):
        return TemporalExpression(
            since=(now - timedelta(days=recent_days)).replace(
                hour=0, minute=0, second=0, microsecond=0
            ),
            until=now,
            period_label=f"recent_{recent_days}_days",
            raw_matches=("recent",),
            is_soft_recency=True,
        )

    # 5. Single bare ISO date fallback.
    if match := _ISO_DATE_RE.search(query):
        s_dt = _parse_iso(match.group(1), end=False)
        e_dt = _parse_iso(match.group(1), end=True)
        return TemporalExpression(
            since=s_dt,
            until=e_dt,
            period_label=f"on_{match.group(1)}",
            raw_matches=(match.group(1),),
        )

    # 6. Bare far-future year (>= current_year + 2) — e.g. "UK GDP growth in 2032".
    # Next-year budgets/projections (current_year + 1, e.g. 2027) remain allowed.
    for yr_match in _BARE_YEAR_RE.finditer(query):
        yr = int(yr_match.group(1))
        if yr >= now.year + 2:
            return TemporalExpression(
                since=_start_of_day(yr, 1, 1),
                until=_end_of_day(yr, 12, 31),
                period_label=f"year_{yr}",
                raw_matches=(str(yr),),
                is_explicit_calendar_window=True,
            )

    return TemporalExpression(since=None, until=None, period_label=None, raw_matches=())
