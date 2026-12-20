"""Unit tests for chunking, provenance gating, and Gemini embedding provider."""

from __future__ import annotations

import math

import httpx
import pytest

from app.knowledge.chunking import (
    chunk_document,
    chunk_text,
    compute_chunk_hash,
    estimate_token_count,
)
from app.knowledge.embeddings.base import validate_embedding_vector
from app.knowledge.embeddings.exceptions import (
    EmbeddingConfigError,
    EmbeddingQuotaError,
    EmbeddingResponseError,
)
from app.knowledge.embeddings.gemini_provider import GeminiEmbeddingProvider
from app.models.document import Document


def _make_doc(
    *,
    completeness: str,
    title: str = "Quarterly Filing Summary",
    snippet: str | None = None,
    permitted_content: str | None = None,
) -> Document:
    return Document(
        source_id=1,
        document_type="news_article",
        title=title,
        snippet=snippet,
        original_url="https://example.com/article",
        canonical_url="https://example.com/article",
        publisher="Example Financial",
        content_hash="abc123",
        content_completeness=completeness,
        permitted_content=permitted_content,
    )


def test_chunk_text_empty_and_short_documents() -> None:
    assert chunk_text("   ", content_type="snippet_only") == []
    drafts = chunk_text("Short headline update.", content_type="metadata_only")
    assert len(drafts) == 1
    assert drafts[0].chunk_index == 0
    assert drafts[0].content_start_offset == 0
    assert drafts[0].content_end_offset == len("Short headline update.")
    assert drafts[0].chunk_hash == compute_chunk_hash("Short headline update.")


def test_chunk_text_long_document_preserves_sentences_overlap_and_offsets() -> None:
    sentences = [
        f"Sentence {i} describes quarterly operating cash flow and balance sheet strength."
        for i in range(1, 25)
    ]
    full_text = " ".join(sentences)
    drafts = chunk_text(
        full_text,
        content_type="permitted_full_text",
        chunking_version="chunk-v1",
        target_tokens=80,
        overlap_tokens=20,
        max_tokens=110,
    )
    assert len(drafts) >= 3
    for idx, draft in enumerate(drafts):
        assert draft.chunk_index == idx
        assert draft.token_count <= 110
        assert full_text[draft.content_start_offset : draft.content_end_offset] == draft.chunk_text
    # Ensure overlap exists between adjacent chunks.
    assert drafts[1].content_start_offset < drafts[0].content_end_offset


def test_chunk_document_respects_content_permissions() -> None:
    # Restricted metadata_only document MUST NOT leak any unauthorized content.
    meta_doc = _make_doc(
        completeness="metadata_only",
        title="Headline Only Record",
        snippet="Should not be treated as full text",
        permitted_content="Must never be indexed when completeness is metadata_only",
    )
    meta_chunks = chunk_document(meta_doc)
    assert len(meta_chunks) == 1
    assert meta_chunks[0].content_type == "metadata_only"
    assert meta_chunks[0].chunk_text == "Headline Only Record"

    # Snippet-only document keeps snippet_only type.
    snip_doc = _make_doc(
        completeness="snippet_only",
        title="Earnings Release",
        snippet="Permitted short summary snippet.",
        permitted_content="Ignored because not marked permitted_full_text.",
    )
    snip_chunks = chunk_document(snip_doc)
    assert len(snip_chunks) == 1
    assert snip_chunks[0].content_type == "snippet_only"
    assert "Permitted short summary snippet." in snip_chunks[0].chunk_text
    assert "Ignored" not in snip_chunks[0].chunk_text

    # Token estimate sanity.
    assert estimate_token_count("") == 0
    assert estimate_token_count("one two three four") == 5


def test_validate_embedding_vector_checks_dims_and_finiteness() -> None:
    vec = validate_embedding_vector([3.0, 4.0], expected_dimensions=2, normalize_l2=True)
    assert math.isclose(vec[0], 0.6, rel_tol=1e-6)
    assert math.isclose(vec[1], 0.8, rel_tol=1e-6)

    with pytest.raises(EmbeddingResponseError):
        validate_embedding_vector([1.0], expected_dimensions=2)
    with pytest.raises(EmbeddingResponseError):
        validate_embedding_vector([float("nan"), 1.0], expected_dimensions=2)
    with pytest.raises(EmbeddingResponseError):
        validate_embedding_vector([float("inf"), 1.0], expected_dimensions=2)
    with pytest.raises(EmbeddingResponseError):
        validate_embedding_vector([0.0, 0.0], expected_dimensions=2)


def test_gemini_embedding_provider_missing_key_and_success() -> None:
    missing = GeminiEmbeddingProvider(api_key="", model="gemini-embedding-001", dimensions=4)
    configured, reason = missing.is_configured()
    assert configured is False
    assert "GEMINI_API_KEY" in (reason or "")
    with pytest.raises(EmbeddingConfigError):
        missing.embed_text("hello")
    missing.close()

    captured_headers: dict[str, str] = {}
    captured_body: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_headers, captured_body
        captured_headers = dict(request.headers)
        assert "key=" not in str(request.url)
        import json

        captured_body = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "embeddings": [
                    {"values": [3.0, 4.0, 0.0, 0.0]},
                    {"values": [0.0, 0.0, 5.0, 0.0]},
                ]
            },
        )

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as raw:
        provider = GeminiEmbeddingProvider(
            api_key="test-secret-key",
            model="gemini-embedding-001",
            dimensions=4,
            requests_per_second=1000.0,
            http_client=raw,
        )
        vecs = provider.embed_batch(["alpha", "beta"])
        assert captured_headers.get("x-goog-api-key") == "test-secret-key"
        reqs = captured_body["requests"]
        assert isinstance(reqs, list)
        assert reqs[0]["outputDimensionality"] == 4
        assert len(vecs) == 2
        assert math.isclose(vecs[0][0], 0.6, rel_tol=1e-6)
        assert math.isclose(vecs[1][2], 1.0, rel_tol=1e-6)


def test_gemini_embedding_provider_retries_429_timeout_and_exhausts() -> None:
    attempts = 0

    def rate_limit_handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(429, headers={"Retry-After": "0"})

    with httpx.Client(transport=httpx.MockTransport(rate_limit_handler)) as raw:
        provider = GeminiEmbeddingProvider(
            api_key="test-key",
            dimensions=4,
            max_retries=2,
            backoff_base_seconds=0.0,
            requests_per_second=1000.0,
            http_client=raw,
        )
        with pytest.raises(EmbeddingQuotaError):
            provider.embed_text("quota test")
    assert attempts == 3

    timeout_attempts = 0

    def timeout_handler(_request: httpx.Request) -> httpx.Response:
        nonlocal timeout_attempts
        timeout_attempts += 1
        raise httpx.ReadTimeout("timed out")

    with httpx.Client(transport=httpx.MockTransport(timeout_handler)) as raw:
        provider = GeminiEmbeddingProvider(
            api_key="test-key",
            dimensions=4,
            max_retries=1,
            backoff_base_seconds=0.0,
            requests_per_second=1000.0,
            http_client=raw,
        )
        with pytest.raises(EmbeddingResponseError):
            provider.embed_text("timeout test")
    assert timeout_attempts == 2
