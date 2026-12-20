"""Evidence-preserving extractive summarization baseline (no LLM API)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from app.intelligence.clustering import extract_keywords

SummaryType = Literal["headline_only", "snippet_extractive", "full_text_extractive"]

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class ExtractiveSummary:
    """Structured summary derived strictly from permitted stored document content."""

    summary_text: str
    summary_type: SummaryType
    source_document_id: int
    generated_at: datetime
    content_completeness: str
    processing_version: str


def build_extractive_summary(
    *,
    document_id: int,
    title: str,
    snippet: str | None,
    description: str | None,
    permitted_content: str | None,
    content_completeness: str,
    processing_version: str,
    max_sentences: int = 2,
    max_chars: int = 320,
) -> ExtractiveSummary:
    """Produce a concise extractive summary without copying excessive source text."""
    now = datetime.now(UTC)

    source_text: str
    summary_type: SummaryType
    if content_completeness == "permitted_full_text" and permitted_content:
        source_text = permitted_content.strip()
        summary_type = "full_text_extractive"
    elif snippet and snippet.strip():
        source_text = snippet.strip()
        summary_type = "snippet_extractive"
    elif description and description.strip():
        source_text = description.strip()
        summary_type = "snippet_extractive"
    else:
        return ExtractiveSummary(
            summary_text=title.strip()[:max_chars],
            summary_type="headline_only",
            source_document_id=document_id,
            generated_at=now,
            content_completeness=content_completeness,
            processing_version=processing_version,
        )

    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(source_text) if len(s.strip()) >= 15]
    if not sentences:
        return ExtractiveSummary(
            summary_text=source_text[:max_chars].rstrip(),
            summary_type=summary_type,
            source_document_id=document_id,
            generated_at=now,
            content_completeness=content_completeness,
            processing_version=processing_version,
        )

    title_keywords = extract_keywords(title)
    scored: list[tuple[float, int, str]] = []
    for idx, sent in enumerate(sentences):
        sent_kw = extract_keywords(sent)
        overlap = len(sent_kw & title_keywords) / len(title_keywords) if title_keywords else 0.0
        # Slight lead-sentence bonus typical in financial journalism.
        position_bonus = 0.25 if idx == 0 else (0.10 if idx == 1 else 0.0)
        length_penalty = 0.15 if len(sent) > 260 else 0.0
        score = overlap + position_bonus - length_penalty
        scored.append((score, idx, sent))

    top_indices = sorted(
        idx for _score, idx, _sent in sorted(scored, key=lambda x: (-x[0], x[1]))[:max_sentences]
    )
    selected = " ".join(sentences[idx] for idx in top_indices).strip()
    if len(selected) > max_chars:
        selected = selected[: max_chars - 3].rstrip() + "..."

    return ExtractiveSummary(
        summary_text=selected,
        summary_type=summary_type,
        source_document_id=document_id,
        generated_at=now,
        content_completeness=content_completeness,
        processing_version=processing_version,
    )
