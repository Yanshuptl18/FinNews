"""Provenance-preserving, copyright-aware document chunking engine."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from app.models.document import Document

_SENTENCE_RE = re.compile(r"[^.!?\n]+(?:[.!?]+(?:\s+|$)|\n+|$)")
_WORD_RE = re.compile(r"\S+")


def estimate_token_count(text: str) -> int:
    """Fast, deterministic word/punctuation token estimate (~1.3x whitespace words)."""
    words = _WORD_RE.findall(text)
    if not words:
        return 0
    return max(1, int(round(len(words) * 1.25)))


def compute_chunk_hash(text: str) -> str:
    """Stable SHA-256 hash over normalized whitespace chunk text."""
    normalized = " ".join(text.split()).strip().lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ChunkDraft:
    """In-memory chunk preserving exact offsets, completeness, and ordering."""

    chunk_index: int
    chunking_version: str
    chunk_text: str
    chunk_hash: str
    token_count: int
    character_count: int
    content_type: str
    content_start_offset: int
    content_end_offset: int


def select_permitted_source_text(doc: Document) -> tuple[str, str]:
    """Select strictly permitted text while keeping completeness labels honest.

    Never reconstructs paywalled text or treats metadata/snippets as full articles.
    """
    title = (doc.title or "").strip()
    completeness = doc.content_completeness

    if completeness == "permitted_full_text" and doc.permitted_content:
        body = doc.permitted_content.strip()
        if title and not body.startswith(title):
            return f"{title}\n\n{body}", "permitted_full_text"
        return body, "permitted_full_text"

    if completeness == "snippet_only":
        snippet = (doc.snippet or doc.description or "").strip()
        if snippet:
            if title and not snippet.startswith(title):
                return f"{title}\n\n{snippet}", "snippet_only"
            return snippet, "snippet_only"

    # metadata_only fallback (or snippet_only with no snippet present).
    if title:
        return title, "metadata_only"
    return "", "metadata_only"


def _split_long_span(
    text: str,
    base_offset: int,
    max_tokens: int,
) -> list[tuple[int, int, str]]:
    """Split a single oversized sentence cleanly on whitespace boundaries."""
    words = [(m.start(), m.end(), m.group(0)) for m in _WORD_RE.finditer(text)]
    if not words:
        return []
    # Conservative word cap derived from 1.25 tokens/word estimate.
    max_words = max(10, int(max_tokens / 1.25))
    parts: list[tuple[int, int, str]] = []
    idx = 0
    while idx < len(words):
        end_idx = min(len(words), idx + max_words)
        start_pos = words[idx][0]
        end_pos = words[end_idx - 1][1]
        segment = text[start_pos:end_pos].strip()
        if segment:
            parts.append((base_offset + start_pos, base_offset + end_pos, segment))
        idx = end_idx
    return parts


def _split_into_sentences(text: str, max_tokens: int) -> list[tuple[int, int, str]]:
    spans: list[tuple[int, int, str]] = []
    for match in _SENTENCE_RE.finditer(text):
        raw = match.group(0)
        stripped = raw.strip()
        if not stripped:
            continue
        leading = len(raw) - len(raw.lstrip())
        start = match.start() + leading
        end = start + len(stripped)
        if estimate_token_count(stripped) > max_tokens:
            spans.extend(_split_long_span(stripped, start, max_tokens))
        else:
            spans.append((start, end, stripped))
    return spans


def chunk_text(
    text: str,
    *,
    content_type: str,
    chunking_version: str = "chunk-v1",
    target_tokens: int = 400,
    overlap_tokens: int = 50,
    max_tokens: int = 500,
) -> list[ChunkDraft]:
    """Chunk text along sentence boundaries with configurable target and overlap."""
    cleaned = text.strip()
    if not cleaned:
        return []

    if overlap_tokens >= target_tokens:
        overlap_tokens = max(0, target_tokens // 4)
    effective_max = max(target_tokens, max_tokens)

    total_tokens = estimate_token_count(cleaned)
    if total_tokens <= effective_max:
        return [
            ChunkDraft(
                chunk_index=0,
                chunking_version=chunking_version,
                chunk_text=cleaned,
                chunk_hash=compute_chunk_hash(cleaned),
                token_count=total_tokens,
                character_count=len(cleaned),
                content_type=content_type,
                content_start_offset=0,
                content_end_offset=len(cleaned),
            )
        ]

    # Calculate offsets against the stripped source string so slices always align.
    sentences = _split_into_sentences(cleaned, effective_max)
    if not sentences:
        return []

    drafts: list[ChunkDraft] = []
    idx = 0
    chunk_index = 0

    while idx < len(sentences):
        window: list[tuple[int, int, str]] = []
        window_tokens = 0
        cursor = idx

        while cursor < len(sentences):
            sent_tokens = estimate_token_count(sentences[cursor][2])
            if window and (window_tokens + sent_tokens) > target_tokens:
                break
            window.append(sentences[cursor])
            window_tokens += sent_tokens
            cursor += 1

        if not window:
            window.append(sentences[cursor])
            cursor += 1

        start_offset = window[0][0]
        end_offset = window[-1][1]
        chunk_body = cleaned[start_offset:end_offset].strip()
        if chunk_body:
            drafts.append(
                ChunkDraft(
                    chunk_index=chunk_index,
                    chunking_version=chunking_version,
                    chunk_text=chunk_body,
                    chunk_hash=compute_chunk_hash(chunk_body),
                    token_count=estimate_token_count(chunk_body),
                    character_count=len(chunk_body),
                    content_type=content_type,
                    content_start_offset=start_offset,
                    content_end_offset=end_offset,
                )
            )
            chunk_index += 1

        if cursor >= len(sentences):
            break

        # Step back by up to overlap_tokens while strictly advancing past idx.
        overlap_accum = 0
        next_idx = cursor
        while next_idx > idx + 1 and overlap_tokens > 0:
            candidate_tokens = estimate_token_count(sentences[next_idx - 1][2])
            if overlap_accum + candidate_tokens > overlap_tokens:
                break
            overlap_accum += candidate_tokens
            next_idx -= 1

        idx = next_idx if next_idx > idx else cursor

    return drafts


def chunk_document(
    doc: Document,
    *,
    chunking_version: str = "chunk-v1",
    target_tokens: int = 400,
    overlap_tokens: int = 50,
    max_tokens: int = 500,
) -> list[ChunkDraft]:
    """Generate provenance-preserving chunks strictly from permitted document content."""
    source_text, content_type = select_permitted_source_text(doc)
    if not source_text:
        return []
    return chunk_text(
        source_text,
        content_type=content_type,
        chunking_version=chunking_version,
        target_tokens=target_tokens,
        overlap_tokens=overlap_tokens,
        max_tokens=max_tokens,
    )
