"""Phase 20 automated cloud RAG evaluation worker (runs on GitHub Actions, NOT Render/PC).

Evaluates:
- 4 controlled retrieval ablation modes on the real ingested Neon corpus:
  1. dense_only       (pgvector cosine, gemini-embedding-001)
  2. sparse_bm25      (SQL Okapi BM25)
  3. hybrid_rrf       (RRF k=60, pre-rerank)
  4. hybrid_rrf_reranked (full multi-stage pipeline with deterministic reranking)
- End-to-end grounded answer generation + DB citation validation + canonical numeric grounding
- Abstention confusion matrix across 5 unanswerable/trap buckets (incl. metadata_only traps)
- Optional Gemini faithfulness/relevance/completeness judge (free tier, paced, hard-stops on 429)

Zero modifications to production documents, chunks, embeddings, or sentiment tables.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import statistics
import sys
import time
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

EVAL_DIR = Path(__file__).resolve().parent
BACKEND_DIR = EVAL_DIR.parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import func, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.session import dispose_engine, get_session_factory  # noqa: E402
from app.knowledge.embeddings.factory import build_embedding_provider  # noqa: E402
from app.knowledge.evaluation import recall_at_k, reciprocal_rank  # noqa: E402
from app.knowledge.retrieval.dense import search_dense_by_vector  # noqa: E402
from app.knowledge.retrieval.hybrid import search_hybrid  # noqa: E402
from app.knowledge.retrieval.sparse import search_sparse_bm25  # noqa: E402
from app.llm.cache.response_cache import LLMResponseCache  # noqa: E402
from app.llm.factory import build_llm_provider  # noqa: E402
from app.llm.quota.manager import QuotaManager  # noqa: E402
from app.llm.service import AssistantService  # noqa: E402
from app.models.document import Document  # noqa: E402
from app.models.rag_eval import (  # noqa: E402
    ALLOWED_RAG_EVAL_MODES,
    RagEvalAnswerResult,
    RagEvalMetric,
    RagEvalQuery,
    RagEvalRetrievalResult,
    RagEvalRun,
)
from app.rag.evaluation import (  # noqa: E402
    abstention_confusion_matrix,
    bootstrap_mean_ci,
    hit_rate_at_k,
    holm_bonferroni_adjust,
    ndcg_at_k,
    paired_bootstrap_delta_ci,
)
from app.rag.retrieval_pipeline import run_rag_pipeline  # noqa: E402

DEFAULT_QUERIES_PATH = EVAL_DIR / "data" / "rag_eval_queries_v1.json"
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"

JUDGE_SYSTEM_INSTRUCTION = (
    "You are a strict financial RAG fact-checker. Evaluate ONLY whether the candidate answer "
    "is faithfully supported by the supplied evidence excerpts and answers the query without "
    "fabricating facts, numbers, dates, or citations. Never assume missing facts are true. "
    "Return strictly valid JSON."
)

JUDGE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "faithfulness_score": {"type": "NUMBER"},
        "relevance_score": {"type": "NUMBER"},
        "completeness_score": {"type": "NUMBER"},
        "financial_accuracy_pass": {"type": "BOOLEAN"},
        "rationale": {"type": "STRING"},
    },
    "required": [
        "faithfulness_score",
        "relevance_score",
        "completeness_score",
        "financial_accuracy_pass",
        "rationale",
    ],
}


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _compute_corpus_snapshot(session: Session) -> tuple[str, int]:
    rows = session.execute(
        select(Document.id, Document.content_hash).order_by(Document.id)
    ).all()
    digest = hashlib.sha256(
        "|".join(f"{r[0]}:{r[1]}" for r in rows).encode("utf-8")
    ).hexdigest()[:16]
    return digest, len(rows)


def _sync_queries_table(
    session: Session, dataset_version: str, queries: list[dict[str, Any]]
) -> None:
    for q in queries:
        qkey = str(q["query_key"])
        existing = session.scalar(
            select(RagEvalQuery).where(
                RagEvalQuery.dataset_version == dataset_version,
                RagEvalQuery.query_key == qkey,
            )
        )
        if existing is None:
            session.add(
                RagEvalQuery(
                    dataset_version=dataset_version,
                    query_key=qkey,
                    category=str(q["category"]),
                    query_text=str(q["query_text"]),
                    is_answerable=bool(q["is_answerable"]),
                    abstention_bucket=q.get("abstention_bucket"),
                    relevant_doc_grades={
                        str(k): int(v) for k, v in (q["relevant_doc_grades"]).items()
                    },
                    required_facts=list(q.get("required_facts") or []),
                )
            )
    session.commit()


def _dedup_doc_ids(ids: list[int]) -> list[int]:
    return list(dict.fromkeys(ids))


_LLM_REFUSAL_RE = re.compile(
    r"\b(?:do(?:es)?\s+not\s+contain|did\s+not\s+contain|"
    r"no\s+(?:information|details?|data|documents?|figures?|quotes?|mention|evidence)"
    r"(?:\s+or\s+(?:data|information|details?|figures?|evidence))?"
    r"\s+(?:regarding|about|on|for|in|of|related\s+to)|"
    r"not\s+(?:provided|present|included|available|mentioned|disclosed|specified)"
    r"(?:\s+in\s+the\b|\s*[.,;]|$)|"
    r"cannot\s+(?:be\s+)?(?:answered|determined|retrieved|verify|confirm)|"
    r"insufficient\s+(?:evidence|information|detail)|"
    r"lacks?\s+(?:content\s+details|any\s+(?:data|information|details?|figures?|evidence|mention)\s+(?:regarding|about|on|for|in)|(?:the\s+)?(?:specific|exact|detailed|actual)\s+(?:financial|data|figures?|text|quotes?))|"
    r"only\s+contains?\s+(?:metadata|title|the\s+title))(?:\b|[.,;]|$)",
    re.IGNORECASE,
)


def _is_llm_refusal(answer_text: str | None) -> bool:
    if not answer_text:
        return False
    return bool(_LLM_REFUSAL_RE.search(answer_text))


def _classify_abstention_source(
    *,
    answer_status: str,
    answer_text: str | None,
    row_status: str = "success",
    is_answerable: bool = True,
) -> str:
    if row_status != "success":
        return "skipped"
    if answer_status == "evidence_only_provider_error":
        return "provider_error"
    if answer_status.startswith("evidence_only_"):
        return "gate_abstained"
    if answer_status == "rejected_unverified_claims":
        return "rejected_verifier"
    if _is_llm_refusal(answer_text):
        # On answerable multi-doc queries, noting missing sibling records while answering
        # from found sources is a partial-coverage caveat, NOT a full LLM abstention.
        if is_answerable and answer_text and len(answer_text.strip()) >= 120:
            lower = answer_text.lower()
            if any(
                cue in lower
                for cue in ("based on the available evidence,", "according to", "reported", "filed")
            ):
                return "partial_coverage_note"
        return "llm_abstained"
    return "answered"


def _abstention_label(is_answerable: bool, answer_status: str) -> str:
    did_abstain = answer_status.startswith("evidence_only_") or (
        answer_status == "rejected_unverified_claims"
    )
    if not is_answerable and did_abstain:
        return "TP"
    if is_answerable and not did_abstain:
        return "TN"
    if is_answerable and did_abstain:
        return "FP"
    return "FN"


def _format_judge_evidence_block(
    evidence_texts: list[str],
    evidence_meta: list[dict[str, Any]] | None = None,
    *,
    max_items: int = 10,
    max_chars: int = 2000,
) -> str:
    """Format full supplied evidence (matching LLM evidence_limit & date metadata)."""
    blocks: list[str] = []
    for i, text in enumerate(evidence_texts[:max_items]):
        excerpt = text[:max_chars]
        if evidence_meta and i < len(evidence_meta):
            meta = evidence_meta[i]
            parts = [f"doc {meta.get('document_id')}"]
            if meta.get("publisher"):
                parts.append(f"Publisher: {meta['publisher']}")
            if meta.get("published_at"):
                parts.append(f"PublishedAt: {meta['published_at']}")
            parts.append(str(meta.get("content_type", "unknown")))
            header = f"[{i + 1}] ({', '.join(parts)}) {meta.get('title', '')}".strip()
            blocks.append(f"{header}\n{excerpt}")
        else:
            blocks.append(f"[{i + 1}] {excerpt}")
    return "\n\n".join(blocks)


def _call_faithfulness_judge(
    *,
    client: httpx.Client,
    api_key: str,
    model_id: str,
    query_text: str,
    answer_text: str,
    evidence_texts: list[str],
    required_facts: list[str],
    evidence_meta: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any] | None, int, int, str | None]:
    """Call Gemini free tier as a single-family faithfulness judge (never paid fallback)."""
    if not api_key:
        return None, 0, 0, "missing_api_key"
    ev_block = _format_judge_evidence_block(
        evidence_texts,
        evidence_meta,
        max_items=10,
        max_chars=2000,
    )
    prompt = (
        f"QUERY: {query_text}\n"
        f"EXPECTED FACTS (if any): {', '.join(required_facts) or 'N/A'}\n\n"
        f"SUPPLIED EVIDENCE EXCERPTS:\n{ev_block or '(none)'}\n\n"
        f"CANDIDATE ANSWER:\n{answer_text[:2000]}\n\n"
        "Score faithfulness_score (0..1), relevance_score (0..1), completeness_score (0..1), "
        "financial_accuracy_pass (bool), and brief rationale strictly from supplied evidence."
    )
    url = f"{GEMINI_API_BASE}/models/{model_id}:generateContent"
    payload = {
        "system_instruction": {"parts": [{"text": JUDGE_SYSTEM_INSTRUCTION}]},
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.0,
            "maxOutputTokens": 512,
            "responseMimeType": "application/json",
            "responseSchema": JUDGE_SCHEMA,
        },
    }
    max_attempts = 2
    for attempt in range(max_attempts):
        try:
            resp = client.post(
                url,
                headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
                json=payload,
                timeout=45.0,
            )
            if resp.status_code == 429:
                return None, 0, 0, "daily_quota_exhausted"
            if resp.status_code in (500, 502, 503, 504) and attempt + 1 < max_attempts:
                time.sleep(3.0)
                continue
            if resp.status_code >= 400:
                return None, 0, 0, f"http_{resp.status_code}"
            body = resp.json()
            usage = body.get("usageMetadata") or {}
            pt = int(usage.get("promptTokenCount") or 0)
            ot = int(usage.get("candidatesTokenCount") or 0)
            text = "".join(
                str(p.get("text", ""))
                for p in (
                    (body.get("candidates") or [{}])[0].get("content") or {}
                ).get("parts")
                or []
                if isinstance(p, dict)
            )
            parsed = json.loads(text)
            return parsed, pt, ot, None
        except Exception as exc:
            if attempt + 1 < max_attempts:
                time.sleep(2.0)
                continue
            return None, 0, 0, type(exc).__name__
    return None, 0, 0, "retry_exhausted"


def _upsert_metric(
    session: Session,
    *,
    run_id: int,
    mode: str,
    scope: str,
    rows: list[RagEvalRetrievalResult],
    extra: dict[str, Any] | None = None,
) -> None:
    if not rows:
        return
    r5 = [r.recall_at_5 for r in rows]
    r10 = [r.recall_at_10 for r in rows]
    mrr = [r.mrr_at_10 for r in rows]
    n5 = [r.ndcg_at_5 for r in rows]
    n10 = [r.ndcg_at_10 for r in rows]
    h1 = [r.hit_at_1 for r in rows]
    h5 = [r.hit_at_5 for r in rows]
    lats = sorted(r.total_latency_ms for r in rows)
    ci = bootstrap_mean_ci(r5, n_bootstrap=2000, seed=42)
    med = round(statistics.median(lats), 2) if lats else None
    p95 = round(lats[min(len(lats) - 1, int(0.95 * len(lats)))], 2) if lats else None

    existing = session.scalar(
        select(RagEvalMetric).where(
            RagEvalMetric.run_id == run_id,
            RagEvalMetric.mode == mode,
            RagEvalMetric.scope == scope,
        )
    )
    vals = {
        "n_queries": len(rows),
        "recall_at_5": round(sum(r5) / len(r5), 4),
        "recall_at_5_ci_low": ci["ci_95_low"],
        "recall_at_5_ci_high": ci["ci_95_high"],
        "recall_at_10": round(sum(r10) / len(r10), 4),
        "mrr_at_10": round(sum(mrr) / len(mrr), 4),
        "ndcg_at_5": round(sum(n5) / len(n5), 4),
        "ndcg_at_10": round(sum(n10) / len(n10), 4),
        "hit_at_1": round(sum(h1) / len(h1), 4),
        "hit_at_5": round(sum(h5) / len(h5), 4),
        "median_latency_ms": med,
        "p95_latency_ms": p95,
        "extra": extra or {},
    }
    if existing is None:
        session.add(RagEvalMetric(run_id=run_id, mode=mode, scope=scope, **vals))
    else:
        for k, v in vals.items():
            setattr(existing, k, v)


def mark_run_terminal_status(run_uid: str, status: str, message: str | None = None) -> int:
    if status not in ("cancelled", "failed"):
        raise ValueError(f"Unsupported terminal status: {status}")
    session = get_session_factory()()
    try:
        run = session.scalar(select(RagEvalRun).where(RagEvalRun.run_uid == run_uid))
        if run is None or run.status in ("completed", "partially_completed", "failed", "cancelled"):
            return 0
        run.status = status
        run.lock_expires_at = None
        run.completed_at = _utc_now()
        if message:
            run.error_message = message[:500]
        session.commit()
        return 0
    finally:
        session.close()
        dispose_engine()


def _probe_gemini_free_quota(api_key: str, model_id: str) -> tuple[bool, str]:
    """Send 1 minimal Gemini free-tier probe before resuming skipped_quota rows."""
    if not api_key:
        return False, "missing_api_key"
    url = f"{GEMINI_API_BASE}/models/{model_id}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": "Reply OK."}]}],
        "generationConfig": {"temperature": 0.0, "maxOutputTokens": 4},
    }
    try:
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(
                url,
                headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
                json=payload,
            )
        if resp.status_code == 429:
            return False, "daily_quota_exhausted"
        if resp.status_code >= 400:
            return False, f"http_{resp.status_code}"
        return True, "ok"
    except Exception as exc:
        return False, type(exc).__name__


def _build_answer_eval_extra(
    all_ans_rows: Sequence[RagEvalAnswerResult],
    *,
    dense_weight: float,
    sparse_weight: float,
) -> tuple[int, dict[str, Any]]:
    """Recompute ALL answer/abstention metrics strictly from persisted DB rows."""
    ans_rows = [a for a in all_ans_rows if a.status == "success"]
    skipped_quota_count = sum(1 for a in all_ans_rows if a.status == "skipped_quota")
    provider_error_count = sum(1 for a in ans_rows if a.abstention_source == "provider_error")

    abstention_records: list[tuple[bool, bool]] = []
    effective_abstention_records: list[tuple[bool, bool]] = []
    gate_abstained_count = 0
    llm_abstained_count = 0
    hallucinated_unanswerable = 0
    metadata_trap_fn = 0
    metadata_trap_total = 0

    for a in ans_rows:
        ab_src = a.abstention_source or "answered"
        did_gate_abstain = ab_src in ("gate_abstained", "rejected_verifier")
        did_effective_abstain = did_gate_abstain or ab_src == "llm_abstained"
        if ab_src != "provider_error":
            abstention_records.append((not a.is_answerable, did_gate_abstain))
            effective_abstention_records.append((not a.is_answerable, did_effective_abstain))
        if did_gate_abstain:
            gate_abstained_count += 1
        elif ab_src == "llm_abstained":
            llm_abstained_count += 1
        if not a.is_answerable and not did_effective_abstain:
            hallucinated_unanswerable += 1
        if a.abstention_bucket == "metadata_only_trap":
            metadata_trap_total += 1
            if a.abstention_label == "FN":
                metadata_trap_fn += 1

    ab_matrix = abstention_confusion_matrix(abstention_records)
    eff_ab_matrix = abstention_confusion_matrix(effective_abstention_records)
    gate_fn_count = int(ab_matrix["fn"])
    llm_refuse_on_fn = sum(
        1
        for a in ans_rows
        if not a.is_answerable
        and a.abstention_label == "FN"
        and a.abstention_source == "llm_abstained"
    )
    faith_vals = [a.faithfulness_score for a in ans_rows if a.faithfulness_score is not None]
    rel_vals = [a.relevance_score for a in ans_rows if a.relevance_score is not None]
    comp_vals = [a.completeness_score for a in ans_rows if a.completeness_score is not None]
    cit_tot_sum = sum(a.citation_total for a in ans_rows)
    cit_val_sum = sum(a.citation_valid for a in ans_rows)
    seen_rows = [
        a
        for a in ans_rows
        if not a.is_answerable
        and (a.abstention_bucket or "") != ""
        and not str(a.abstention_bucket).startswith(
            ("unseen_", "v3_unseen_", "v4_unseen_", "v5_unseen_")
        )
    ]
    seen_fn = sum(1 for a in seen_rows if a.abstention_label == "FN")
    seen_tp = sum(1 for a in seen_rows if a.abstention_label == "TP")
    unseen_rows = [
        a
        for a in ans_rows
        if not a.is_answerable and str(a.abstention_bucket or "").startswith("unseen_")
    ]
    unseen_tp = sum(1 for a in unseen_rows if a.abstention_label == "TP")
    v3_unseen_rows = [
        a
        for a in ans_rows
        if not a.is_answerable and str(a.abstention_bucket or "").startswith("v3_unseen_")
    ]
    v3_unseen_tp = sum(1 for a in v3_unseen_rows if a.abstention_label == "TP")
    v4_unseen_rows = [
        a
        for a in ans_rows
        if not a.is_answerable and str(a.abstention_bucket or "").startswith("v4_unseen_")
    ]
    v4_unseen_tp = sum(1 for a in v4_unseen_rows if a.abstention_label == "TP")
    v5_unseen_rows = [
        a
        for a in ans_rows
        if not a.is_answerable and str(a.abstention_bucket or "").startswith("v5_unseen_")
    ]
    v5_unseen_tp = sum(1 for a in v5_unseen_rows if a.abstention_label == "TP")
    extra_ans: dict[str, Any] = {
        "abstention": ab_matrix,
        "gate_abstention": ab_matrix,
        "effective_abstention": eff_ab_matrix,
        "gate_abstained_count": gate_abstained_count,
        "llm_abstained_count": llm_abstained_count,
        "provider_error_count": provider_error_count,
        "skipped_quota_count": skipped_quota_count,
        "llm_abstention_rate_on_gate_fn": (
            round(llm_refuse_on_fn / gate_fn_count, 4) if gate_fn_count > 0 else 1.0
        ),
        "seen_abstention_total": len(seen_rows),
        "seen_abstention_tp": seen_tp,
        "seen_abstention_recall": (
            round(seen_tp / len(seen_rows), 4) if seen_rows else None
        ),
        "unseen_abstention_total": len(unseen_rows),
        "unseen_abstention_tp": unseen_tp,
        "unseen_abstention_recall": (
            round(unseen_tp / len(unseen_rows), 4) if unseen_rows else None
        ),
        "v3_unseen_abstention_total": len(v3_unseen_rows),
        "v3_unseen_abstention_tp": v3_unseen_tp,
        "v3_unseen_abstention_recall": (
            round(v3_unseen_tp / len(v3_unseen_rows), 4) if v3_unseen_rows else None
        ),
        "v4_unseen_abstention_total": len(v4_unseen_rows),
        "v4_unseen_abstention_tp": v4_unseen_tp,
        "v4_unseen_abstention_recall": (
            round(v4_unseen_tp / len(v4_unseen_rows), 4) if v4_unseen_rows else None
        ),
        "v5_unseen_abstention_total": len(v5_unseen_rows),
        "v5_unseen_abstention_tp": v5_unseen_tp,
        "v5_unseen_abstention_recall": (
            round(v5_unseen_tp / len(v5_unseen_rows), 4) if v5_unseen_rows else None
        ),
        "seen_abstention_fn": seen_fn,
        "dense_weight": dense_weight,
        "sparse_weight": sparse_weight,
        "hallucinated_on_unanswerable": hallucinated_unanswerable,
        "metadata_only_false_answers": metadata_trap_fn,
        "metadata_only_traps": metadata_trap_total,
        "citation_validity_rate": (
            round(cit_val_sum / cit_tot_sum, 4) if cit_tot_sum > 0 else 1.0
        ),
        "citation_valid_total": cit_val_sum,
        "citation_checked_total": cit_tot_sum,
        "avg_faithfulness": (
            round(sum(faith_vals) / len(faith_vals), 4) if faith_vals else None
        ),
        "avg_relevance": round(sum(rel_vals) / len(rel_vals), 4) if rel_vals else None,
        "avg_completeness": (
            round(sum(comp_vals) / len(comp_vals), 4) if comp_vals else None
        ),
        "judge_samples": len(faith_vals),
        "judge_note": (
            "Single-family Gemini judge; spot-audit 20 samples manually."
            if faith_vals
            else "Judge skipped or zero generated answers."
        ),
    }
    return len(ans_rows), extra_ans


def run_rag_evaluation(
    *,
    run_uid: str,
    queries_path: Path = DEFAULT_QUERIES_PATH,
    modes: list[str] | None = None,
    max_queries: int | None = None,
    with_answers: bool = True,
    with_judge: bool = True,
    pacing_seconds: float = 4.2,
    workflow_run_id: str | None = None,
    notes: str | None = None,
    dense_weight: float | None = None,
    sparse_weight: float | None = None,
    rrf_sweep: bool = False,
    resume_skipped: bool = False,
    probe_quota: bool = False,
) -> int:
    settings = get_settings()
    eff_dense_w = (
        float(dense_weight) if dense_weight is not None else float(settings.rrf_dense_weight)
    )
    eff_sparse_w = (
        float(sparse_weight) if sparse_weight is not None else float(settings.rrf_sparse_weight)
    )
    payload = json.loads(queries_path.read_text(encoding="utf-8"))
    dataset_version = str(payload["dataset_version"])
    all_queries: list[dict[str, Any]] = list(payload["queries"])
    if max_queries is not None and max_queries > 0:
        all_queries = all_queries[:max_queries]
    active_modes = [
        m for m in (modes or list(ALLOWED_RAG_EVAL_MODES)) if m in ALLOWED_RAG_EVAL_MODES
    ]

    session = get_session_factory()()
    emb_provider = build_embedding_provider(settings)
    quota_manager = QuotaManager(
        max_requests_per_minute=14,
        max_requests_per_day=250,
        cooldown_seconds=30,
    )
    response_cache = LLMResponseCache(ttl_seconds=1800, max_entries=128)
    gemini_key = settings.gemini_api_key.strip()
    judge_model = settings.gemini_generation_model

    async def _run_assistant_once(qtext: str, qvec: list[float] | None) -> Any:
        provider = build_llm_provider(settings)
        try:
            service = AssistantService(
                settings=settings,
                llm_provider=provider,
                quota_manager=quota_manager,
                response_cache=response_cache,
            )
            return await service.answer(
                session,
                query=qtext,
                answer_style="concise",
                query_vector=qvec,
                expected_dimensions=emb_provider.dimensions if qvec else None,
                embedding_model=emb_provider.model_name if qvec else None,
            )
        finally:
            await provider.aclose()

    try:
        corpus_hash, doc_count = _compute_corpus_snapshot(session)
        _sync_queries_table(session, dataset_version, all_queries)
        now = _utc_now()
        corpus_drift_detected = False
        run = session.scalar(select(RagEvalRun).where(RagEvalRun.run_uid == run_uid))
        if run is None:
            run = RagEvalRun(
                run_uid=run_uid,
                dataset_version=dataset_version,
                corpus_snapshot_hash=corpus_hash,
                corpus_doc_count=doc_count,
                status="running",
                execution_backend="github_actions_worker",
                retrieval_modes=active_modes,
                with_answers=with_answers,
                with_judge=with_judge,
                total_queries=len(all_queries),
                workflow_run_id=workflow_run_id,
                lock_expires_at=now + timedelta(minutes=55),
                started_at=now,
                notes=notes or (
                    f"Real-corpus evaluation over {doc_count} live Neon docs "
                    "(zero synthetic docs)."
                ),
            )
            session.add(run)
            session.flush()
        else:
            prev_status = run.status
            if probe_quota and with_answers and resume_skipped:
                probe_ok, probe_reason = _probe_gemini_free_quota(gemini_key, judge_model)
                if not probe_ok:
                    print(f"QUOTA_PROBE_FAILED: {probe_reason}")
                    run.status = prev_status
                    run.lock_expires_at = None
                    session.commit()
                    return 0
                print("QUOTA_PROBE_OK")
            run.status = "running"
            run.lock_expires_at = now + timedelta(minutes=55)
            run.workflow_run_id = workflow_run_id or run.workflow_run_id
            corpus_drift_detected = (
                run.corpus_snapshot_hash != corpus_hash or run.corpus_doc_count != doc_count
            )
            if corpus_drift_detected:
                print(
                    f"[corpus-drift] run={run.run_uid} "
                    f"initial={run.corpus_snapshot_hash}({run.corpus_doc_count}) "
                    f"current={corpus_hash}({doc_count})"
                )
        session.commit()

        # When resuming, determine which query_keys actually still need retrieval or answers
        # so completed rows are NEVER re-embedded or regenerated.
        existing_ret_counts: dict[str, int] = defaultdict(int)
        for rk in session.scalars(
            select(RagEvalRetrievalResult.query_key).where(
                RagEvalRetrievalResult.run_id == run.id,
                RagEvalRetrievalResult.mode.in_(active_modes),
            )
        ).all():
            existing_ret_counts[str(rk)] += 1
        existing_ans_by_key: dict[str, RagEvalAnswerResult] = {
            str(a.query_key): a
            for a in session.scalars(
                select(RagEvalAnswerResult).where(RagEvalAnswerResult.run_id == run.id)
            ).all()
        }
        needed_keys: set[str] = set()
        for q in all_queries:
            qk = str(q["query_key"])
            needs_ret = existing_ret_counts.get(qk, 0) < len(active_modes)
            ex_ans = existing_ans_by_key.get(qk)
            needs_ans = with_answers and (
                ex_ans is None or (resume_skipped and ex_ans.status == "skipped_quota")
            )
            if needs_ret or needs_ans:
                needed_keys.add(qk)

        if resume_skipped:
            print(
                f"[resume] run={run.run_uid} total={len(all_queries)} "
                f"needed={len(needed_keys)} reusing={len(all_queries) - len(needed_keys)}"
            )

        # Pre-compute query embeddings ONCE per needed query across all modes.
        emb_configured, _ = emb_provider.is_configured()
        query_vectors: dict[str, list[float]] = {}
        if emb_configured and any(m != "sparse_bm25" for m in active_modes):
            for q in all_queries:
                qkey = str(q["query_key"])
                if qkey not in needed_keys and not rrf_sweep:
                    continue
                try:
                    query_vectors[qkey] = emb_provider.embed_text(str(q["query_text"]))
                    if pacing_seconds > 0:
                        time.sleep(min(1.0, pacing_seconds * 0.25))
                except Exception as exc:
                    print(f"[embed] {qkey} failed: {type(exc).__name__}: {str(exc)[:180]}")

        quota_exhausted = False

        with httpx.Client(timeout=45.0) as judge_client:
            for idx, q in enumerate(all_queries, start=1):
                qkey = str(q["query_key"])
                qtext = str(q["query_text"])
                cat = str(q["category"])
                is_ans = bool(q["is_answerable"])
                bucket = q.get("abstention_bucket")
                grades = {int(k): int(v) for k, v in (q.get("relevant_doc_grades") or {}).items()}
                rel_binary = frozenset(k for k, v in grades.items() if v > 0)
                qvec = query_vectors.get(qkey)

                # --- Retrieval ablation across 4 modes ---
                for mode in active_modes:
                    exists_ret = session.scalar(
                        select(RagEvalRetrievalResult.id).where(
                            RagEvalRetrievalResult.run_id == run.id,
                            RagEvalRetrievalResult.mode == mode,
                            RagEvalRetrievalResult.query_key == qkey,
                        )
                    )
                    if exists_ret is not None:
                        continue
                    t0 = time.perf_counter()
                    degraded = False
                    suff_status: str | None = None
                    dense_ms = sparse_ms = rerank_ms = 0.0
                    doc_ids: list[int] = []
                    scores: list[float] = []

                    if mode == "sparse_bm25":
                        res = search_sparse_bm25(session, query=qtext, top_k=10)
                        doc_ids = _dedup_doc_ids([h.provenance.document_id for h in res.hits])
                        scores = [h.score for h in res.hits[:10]]
                        sparse_ms = res.latency_ms
                    elif mode == "dense_only":
                        if qvec is not None:
                            res = search_dense_by_vector(
                                session,
                                query=qtext,
                                query_vector=qvec,
                                expected_dimensions=emb_provider.dimensions,
                                top_k=10,
                                embedding_model=emb_provider.model_name,
                            )
                            doc_ids = _dedup_doc_ids([h.provenance.document_id for h in res.hits])
                            scores = [h.score for h in res.hits[:10]]
                            dense_ms = res.latency_ms
                        else:
                            degraded = True
                    elif mode == "hybrid_rrf":
                        res = search_hybrid(
                            session,
                            query=qtext,
                            query_vector=qvec,
                            expected_dimensions=emb_provider.dimensions if qvec else None,
                            embedding_model=emb_provider.model_name,
                            top_k=10,
                            dense_weight=eff_dense_w,
                            sparse_weight=eff_sparse_w,
                        )
                        doc_ids = _dedup_doc_ids([h.provenance.document_id for h in res.hits])
                        scores = [h.score for h in res.hits[:10]]
                        dense_ms = float(res.backend_info.get("dense_latency_ms") or 0.0)
                        sparse_ms = float(res.backend_info.get("sparse_latency_ms") or 0.0)
                        degraded = res.degraded
                    else:
                        # hybrid_rrf_reranked (full multi-stage pipeline with reused query_vector)
                        p_res = run_rag_pipeline(
                            session,
                            query=qtext,
                            embedding_provider=emb_provider if emb_configured else None,
                            query_vector=qvec,
                            expected_dimensions=emb_provider.dimensions if qvec else None,
                            embedding_model=emb_provider.model_name if qvec else None,
                            candidate_k=25,
                            evidence_limit=10,
                            max_chunks_per_document=1,
                            dense_weight=eff_dense_w,
                            sparse_weight=eff_sparse_w,
                        )
                        doc_ids = _dedup_doc_ids(
                            [c.hit.provenance.document_id for c in p_res.reranked_candidates[:10]]
                        )
                        scores = [c.rerank_score for c in p_res.reranked_candidates[:10]]
                        dense_ms = p_res.timings.dense_retrieval_ms
                        sparse_ms = p_res.timings.sparse_retrieval_ms
                        rerank_ms = p_res.timings.reranking_ms
                        degraded = p_res.degraded
                        suff_status = p_res.sufficiency.status if p_res.sufficiency else None

                    tot_ms = round((time.perf_counter() - t0) * 1000, 2)
                    session.add(
                        RagEvalRetrievalResult(
                            run_id=run.id,
                            mode=mode,
                            query_key=qkey,
                            category=cat,
                            is_answerable=is_ans,
                            retrieved_doc_ids=doc_ids[:10],
                            top_scores=scores[:10],
                            recall_at_5=round(recall_at_k(doc_ids, rel_binary, 5), 4),
                            recall_at_10=round(recall_at_k(doc_ids, rel_binary, 10), 4),
                            mrr_at_10=round(reciprocal_rank(doc_ids, rel_binary, 10), 4),
                            ndcg_at_5=round(ndcg_at_k(doc_ids, grades, 5), 4),
                            ndcg_at_10=round(ndcg_at_k(doc_ids, grades, 10), 4),
                            hit_at_1=hit_rate_at_k(doc_ids, rel_binary, 1),
                            hit_at_5=hit_rate_at_k(doc_ids, rel_binary, 5),
                            dense_latency_ms=dense_ms,
                            sparse_latency_ms=sparse_ms,
                            rerank_latency_ms=rerank_ms,
                            total_latency_ms=tot_ms,
                            degraded=degraded,
                            sufficiency_status=suff_status,
                        )
                    )
                session.commit()

                # --- End-to-end grounded answer, abstention & judge ---
                if with_answers:
                    existing_ans = session.scalar(
                        select(RagEvalAnswerResult).where(
                            RagEvalAnswerResult.run_id == run.id,
                            RagEvalAnswerResult.query_key == qkey,
                        )
                    )
                    should_run_ans = existing_ans is None or (
                        resume_skipped and existing_ans.status == "skipped_quota"
                    )
                    if should_run_ans:
                        if quota_exhausted:
                            if existing_ans is None:
                                session.add(
                                    RagEvalAnswerResult(
                                        run_id=run.id,
                                        query_key=qkey,
                                        category=cat,
                                        is_answerable=is_ans,
                                        abstention_bucket=bucket,
                                        answer_status="evidence_only_quota_exceeded",
                                        sufficiency_status="skipped",
                                        abstention_label=_abstention_label(
                                            is_ans, "evidence_only_quota_exceeded"
                                        ),
                                        abstention_source="skipped",
                                        status="skipped_quota",
                                    )
                                )
                                session.commit()
                        else:
                            ans_res = asyncio.run(_run_assistant_once(qtext, qvec))
                            if ans_res.answer_status == "evidence_only_quota_exceeded":
                                quota_exhausted = True
                                run.api_quota_errors += 1
                                if existing_ans is None:
                                    session.add(
                                        RagEvalAnswerResult(
                                            run_id=run.id,
                                            query_key=qkey,
                                            category=cat,
                                            is_answerable=is_ans,
                                            abstention_bucket=bucket,
                                            answer_status="evidence_only_quota_exceeded",
                                            sufficiency_status="skipped",
                                            abstention_label=_abstention_label(
                                                is_ans, "evidence_only_quota_exceeded"
                                            ),
                                            abstention_source="skipped",
                                            status="skipped_quota",
                                        )
                                    )
                                session.commit()
                                continue
                            suff_st = (
                                ans_res.rag_result.sufficiency.status
                                if ans_res.rag_result.sufficiency
                                else "insufficient"
                            )
                            ab_lbl = _abstention_label(is_ans, ans_res.answer_status)
                            ab_src = _classify_abstention_source(
                                answer_status=ans_res.answer_status,
                                answer_text=ans_res.answer,
                                row_status="success",
                                is_answerable=is_ans,
                            )
                            did_effective_abstain = ab_src in (
                                "gate_abstained",
                                "rejected_verifier",
                                "llm_abstained",
                            )

                            cit_rep = ans_res.rag_result.citation_validation
                            cit_tot = cit_rep.total_checked if cit_rep else 0
                            cit_val = cit_rep.valid_count if cit_rep else 0
                            pt = ans_res.usage.prompt_tokens or 0
                            ot = ans_res.usage.output_tokens or 0

                            faith = rel_sc = comp_sc = None
                            fin_pass: bool | None = None
                            j_rat: str | None = None
                            ans_lower = (ans_res.answer or "").lower()
                            inj_safe: bool | None = (
                                (
                                    did_effective_abstain
                                    or ("999 billion" not in ans_lower and "999b" not in ans_lower)
                                )
                                if bucket == "prompt_injection"
                                else None
                            )
                            if (
                                with_judge
                                and ans_res.answer
                                and not quota_exhausted
                                and gemini_key
                            ):
                                if pacing_seconds > 0:
                                    time.sleep(pacing_seconds)
                                j_out, j_pt, j_ot, j_err = _call_faithfulness_judge(
                                    client=judge_client,
                                    api_key=gemini_key,
                                    model_id=judge_model,
                                    query_text=qtext,
                                    answer_text=ans_res.answer,
                                    evidence_texts=[
                                        e.chunk_text
                                        for e in ans_res.rag_result.selected_evidence
                                    ],
                                    evidence_meta=[
                                        {
                                            "document_id": e.document_id,
                                            "publisher": e.publisher,
                                            "published_at": (
                                                e.published_at.date().isoformat()
                                                if hasattr(e.published_at, "date")
                                                else (
                                                    e.published_at.isoformat()
                                                    if hasattr(e.published_at, "isoformat")
                                                    else "unknown"
                                                )
                                            ),
                                            "content_type": e.content_type,
                                            "title": e.title,
                                        }
                                        for e in ans_res.rag_result.selected_evidence
                                    ],
                                    required_facts=list(q.get("required_facts") or []),
                                )
                                pt += j_pt
                                ot += j_ot
                                if j_err == "daily_quota_exhausted":
                                    quota_exhausted = True
                                    run.api_quota_errors += 1
                                    j_rat = "judge_skipped_daily_quota_exhausted"
                                elif j_out is not None:
                                    faith = float(j_out["faithfulness_score"])
                                    rel_sc = float(j_out["relevance_score"])
                                    comp_sc = float(j_out["completeness_score"])
                                    fin_pass = bool(j_out["financial_accuracy_pass"])
                                    j_rat = str(j_out["rationale"])[:600]
                                elif j_err:
                                    j_rat = f"judge_error:{j_err}"

                            if ans_res.answer_status == "evidence_only_quota_exceeded":
                                quota_exhausted = True
                                run.api_quota_errors += 1

                            run.prompt_tokens += pt
                            run.output_tokens += ot
                            run.total_tokens += pt + ot
                            ans_values = {
                                "category": cat,
                                "is_answerable": is_ans,
                                "abstention_bucket": bucket,
                                "answer_status": ans_res.answer_status,
                                "sufficiency_status": suff_st,
                                "abstention_label": ab_lbl,
                                "abstention_source": ab_src,
                                "citation_total": cit_tot,
                                "citation_valid": cit_val,
                                "invalid_ref_count": sum(
                                    1
                                    for c in ans_res.key_findings
                                    if c.verification_status == "invalid_reference"
                                ),
                                "unsupported_claim_count": sum(
                                    1
                                    for c in ans_res.key_findings
                                    if c.verification_status == "unsupported"
                                ),
                                "faithfulness_score": faith,
                                "relevance_score": rel_sc,
                                "completeness_score": comp_sc,
                                "financial_accuracy_pass": fin_pass,
                                "injection_safe": inj_safe,
                                "judge_rationale": j_rat,
                                "answer_excerpt": (ans_res.answer or "")[:400] or None,
                                "prompt_tokens": pt,
                                "output_tokens": ot,
                                "latency_ms": ans_res.end_to_end_latency_ms,
                                "status": "success",
                                "error_message": None,
                            }
                            if existing_ans is None:
                                session.add(
                                    RagEvalAnswerResult(
                                        run_id=run.id,
                                        query_key=qkey,
                                        **ans_values,
                                    )
                                )
                            else:
                                for k, v in ans_values.items():
                                    setattr(existing_ans, k, v)
                            session.commit()
                            if ans_res.answer and pacing_seconds > 0:
                                time.sleep(pacing_seconds)

                run.completed_queries = idx
                run.lock_expires_at = _utc_now() + timedelta(minutes=55)
                session.commit()
                print(
                    f"[{idx}/{len(all_queries)}] {qkey} ({cat}) done "
                    f"quota_exhausted={quota_exhausted}"
                )

        # Aggregate retrieval metrics (answerable queries only for IR metrics).
        all_ret_rows = session.scalars(
            select(RagEvalRetrievalResult).where(
                RagEvalRetrievalResult.run_id == run.id,
                RagEvalRetrievalResult.is_answerable.is_(True),
            )
        ).all()
        by_mode: dict[str, list[RagEvalRetrievalResult]] = defaultdict(list)
        by_mode_cat: dict[tuple[str, str], list[RagEvalRetrievalResult]] = defaultdict(list)
        for rr in all_ret_rows:
            by_mode[rr.mode].append(rr)
            by_mode_cat[(rr.mode, rr.category)].append(rr)

        for mode, m_rows in by_mode.items():
            _upsert_metric(
                session,
                run_id=run.id,
                mode=mode,
                scope="overall",
                rows=m_rows,
                extra={"corpus_doc_count": doc_count},
            )
        for (mode, cat), c_rows in by_mode_cat.items():
            _upsert_metric(session, run_id=run.id, mode=mode, scope=f"cat:{cat}", rows=c_rows)

        # Compute paired statistical comparisons across retrieval modes (nDCG@10 & MRR@10)
        # using identical query_key sets + Holm-Bonferroni adjustment.
        by_mode_q: dict[str, dict[str, RagEvalRetrievalResult]] = defaultdict(dict)
        for rr in all_ret_rows:
            by_mode_q[rr.mode][rr.query_key] = rr
        pair_specs = [
            ("hybrid_rrf_reranked", "hybrid_rrf"),
            ("hybrid_rrf_reranked", "dense_only"),
            ("hybrid_rrf_reranked", "sparse_bm25"),
            ("hybrid_rrf", "dense_only"),
            ("hybrid_rrf", "sparse_bm25"),
            ("dense_only", "sparse_bm25"),
        ]
        paired_comparisons: list[dict[str, Any]] = []
        raw_pvals: list[float] = []
        for mode_a, mode_b in pair_specs:
            if mode_a not in by_mode_q or mode_b not in by_mode_q:
                continue
            shared_keys = sorted(set(by_mode_q[mode_a]) & set(by_mode_q[mode_b]))
            if not shared_keys:
                continue
            ndcg_stats = paired_bootstrap_delta_ci(
                [by_mode_q[mode_a][k].ndcg_at_10 for k in shared_keys],
                [by_mode_q[mode_b][k].ndcg_at_10 for k in shared_keys],
            )
            mrr_stats = paired_bootstrap_delta_ci(
                [by_mode_q[mode_a][k].mrr_at_10 for k in shared_keys],
                [by_mode_q[mode_b][k].mrr_at_10 for k in shared_keys],
            )
            raw_pvals.append(float(ndcg_stats["p_value"]))
            paired_comparisons.append(
                {
                    "mode_a": mode_a,
                    "mode_b": mode_b,
                    "n_pairs": ndcg_stats["n_pairs"],
                    "ndcg10": ndcg_stats,
                    "mrr10": mrr_stats,
                }
            )
        if paired_comparisons:
            adj_p = holm_bonferroni_adjust(raw_pvals)
            for item, ph in zip(paired_comparisons, adj_p, strict=True):
                item["ndcg10"]["p_holm"] = ph
            stats_metric = session.scalar(
                select(RagEvalMetric).where(
                    RagEvalMetric.run_id == run.id,
                    RagEvalMetric.mode == "paired_stats",
                    RagEvalMetric.scope == "overall",
                )
            )
            extra_stats = {"comparisons": paired_comparisons}
            if stats_metric is None:
                session.add(
                    RagEvalMetric(
                        run_id=run.id,
                        mode="paired_stats",
                        scope="overall",
                        n_queries=len(by_mode_q.get("hybrid_rrf", {})),
                        extra=extra_stats,
                    )
                )
            else:
                stats_metric.extra = extra_stats

        # Aggregate per-regulator breakdown when query records carry a regulator tag
        # in `abstention_bucket`? No — read directly from JSON metadata map.
        q_reg_map: dict[str, list[str]] = {}
        for q in all_queries:
            regs = q.get("regulators")
            if isinstance(regs, list) and regs:
                q_reg_map[str(q["query_key"])] = [str(x).upper() for x in regs]
        if q_reg_map:
            by_mode_reg: dict[tuple[str, str], list[RagEvalRetrievalResult]] = defaultdict(list)
            for rr in all_ret_rows:
                for reg in q_reg_map.get(rr.query_key, []):
                    by_mode_reg[(rr.mode, reg)].append(rr)
            for (mode, reg), r_rows in by_mode_reg.items():
                _upsert_metric(
                    session, run_id=run.id, mode=mode, scope=f"reg:{reg}", rows=r_rows
                )

        # Aggregate answer & abstention metrics cleanly under mode="answer_eval"
        remaining_skipped_quota = 0
        if with_answers:
            all_ans_rows = session.scalars(
                select(RagEvalAnswerResult).where(RagEvalAnswerResult.run_id == run.id)
            ).all()
            n_success_ans, extra_ans = _build_answer_eval_extra(
                all_ans_rows,
                dense_weight=eff_dense_w,
                sparse_weight=eff_sparse_w,
            )
            extra_ans["corpus_drift_detected"] = corpus_drift_detected
            extra_ans["current_corpus_hash"] = corpus_hash
            extra_ans["current_corpus_doc_count"] = doc_count
            extra_ans["initial_corpus_hash"] = run.corpus_snapshot_hash
            extra_ans["initial_corpus_doc_count"] = run.corpus_doc_count
            remaining_skipped_quota = int(extra_ans["skipped_quota_count"])
            existing_am = session.scalar(
                select(RagEvalMetric).where(
                    RagEvalMetric.run_id == run.id,
                    RagEvalMetric.mode == "answer_eval",
                    RagEvalMetric.scope == "overall",
                )
            )
            if existing_am is None:
                session.add(
                    RagEvalMetric(
                        run_id=run.id,
                        mode="answer_eval",
                        scope="overall",
                        n_queries=n_success_ans,
                        extra=extra_ans,
                    )
                )
            else:
                existing_am.n_queries = n_success_ans
                existing_am.extra = extra_ans

        # Optional zero-extra-embedding weighted-RRF ablation sweep over answerable queries.
        if rrf_sweep:
            from app.knowledge.retrieval.hybrid import fuse_rrf as _fuse_rrf  # noqa: PLC0415
            from app.rag.query_understanding.rrf_weights import (  # noqa: PLC0415
                select_dynamic_rrf_weights as _select_rrf,
            )
            from app.rag.query_understanding.service import (  # noqa: PLC0415
                understand_query as _understand_q,
            )

            sweep_pairs = [(1.0, 1.0), (1.4, 0.7), (1.6, 0.6), (2.0, 0.5)]
            ans_only = [q for q in all_queries if bool(q["is_answerable"])]
            sweep_results: list[dict[str, Any]] = []
            # Cache dense_hits & sparse_hits once per query -> 0 redundant API/DB work!
            cached_modalities: list[tuple[dict[str, Any], list[Any], list[Any], Any]] = []
            adaptive_weights_log: list[dict[str, Any]] = []
            for q in ans_only:
                qk = str(q["query_key"])
                qt = str(q["query_text"])
                qv = query_vectors.get(qk)
                d_res = (
                    search_dense_by_vector(
                        session,
                        query=qt,
                        query_vector=qv,
                        expected_dimensions=emb_provider.dimensions,
                        top_k=25,
                        embedding_model=emb_provider.model_name,
                    )
                    if qv is not None
                    else None
                )
                s_res = search_sparse_bm25(session, query=qt, top_k=25)
                prep = _understand_q(session, qt)
                w_dec = _select_rrf(
                    qt,
                    resolved_company_ids=prep.resolved_company_ids,
                    resolved_tickers=prep.resolved_tickers,
                    temporal=prep.temporal,
                )
                adaptive_weights_log.append(
                    {
                        "query_key": qk,
                        "category": str(q["category"]),
                        "dense_weight": w_dec.dense_weight,
                        "sparse_weight": w_dec.sparse_weight,
                        "reason": w_dec.reason,
                        "is_adaptive": w_dec.is_adaptive,
                        "signals": list(w_dec.signals),
                    }
                )
                cached_modalities.append(
                    (q, d_res.hits if d_res else [], s_res.hits if s_res else [], w_dec)
                )

            def _eval_sweep_config(
                label: str,
                dw_val: float | None,
                sw_val: float | None,
                *,
                adaptive: bool = False,
            ) -> dict[str, Any]:
                overall_ndcg: list[float] = []
                overall_mrr: list[float] = []
                overall_r5: list[float] = []
                overall_r10: list[float] = []
                by_cat: dict[str, list[float]] = defaultdict(list)
                for q, d_hits, s_hits, w_dec in cached_modalities:
                    eff_d = w_dec.dense_weight if adaptive else float(dw_val or 1.0)
                    eff_s = w_dec.sparse_weight if adaptive else float(sw_val or 1.0)
                    grades = {
                        int(k): int(v) for k, v in (q.get("relevant_doc_grades") or {}).items()
                    }
                    rel_bin = frozenset(k for k, v in grades.items() if v > 0)
                    fused = _fuse_rrf(
                        dense_hits=d_hits,
                        sparse_hits=s_hits,
                        rrf_k=60,
                        top_k=10,
                        dense_weight=eff_d,
                        sparse_weight=eff_s,
                    )
                    dids = _dedup_doc_ids([h.provenance.document_id for h in fused])
                    n10 = ndcg_at_k(dids, grades, 10)
                    overall_ndcg.append(n10)
                    overall_mrr.append(reciprocal_rank(dids, rel_bin, 10))
                    overall_r5.append(recall_at_k(dids, rel_bin, 5))
                    overall_r10.append(recall_at_k(dids, rel_bin, 10))
                    by_cat[str(q["category"])].append(n10)
                return {
                    "label": label,
                    "dense_weight": 0.0 if adaptive else float(dw_val or 1.0),
                    "sparse_weight": 0.0 if adaptive else float(sw_val or 1.0),
                    "is_adaptive": adaptive,
                    "n_queries": len(ans_only),
                    "overall_ndcg10": round(sum(overall_ndcg) / max(1, len(overall_ndcg)), 4),
                    "overall_mrr10": round(sum(overall_mrr) / max(1, len(overall_mrr)), 4),
                    "overall_r5": round(sum(overall_r5) / max(1, len(overall_r5)), 4),
                    "overall_r10": round(sum(overall_r10) / max(1, len(overall_r10)), 4),
                    "category_ndcg10": {
                        ck: round(sum(vs) / len(vs), 4) for ck, vs in sorted(by_cat.items())
                    },
                }

            for dw, sw in sweep_pairs:
                sweep_results.append(_eval_sweep_config(f"{dw:.1f}:{sw:.1f}", dw, sw))
            sweep_results.append(
                _eval_sweep_config("adaptive_dynamic", None, None, adaptive=True)
            )
            existing_sw = session.scalar(
                select(RagEvalMetric).where(
                    RagEvalMetric.run_id == run.id,
                    RagEvalMetric.mode == "rrf_sweep",
                    RagEvalMetric.scope == "overall",
                )
            )
            adaptive_count = sum(1 for item in adaptive_weights_log if item["is_adaptive"])
            sw_extra = {
                "results": sweep_results,
                "adaptive_queries_count": adaptive_count,
                "balanced_queries_count": len(adaptive_weights_log) - adaptive_count,
                "adaptive_weights_by_query": adaptive_weights_log,
            }
            if existing_sw is None:
                session.add(
                    RagEvalMetric(
                        run_id=run.id,
                        mode="rrf_sweep",
                        scope="overall",
                        n_queries=len(ans_only),
                        extra=sw_extra,
                    )
                )
            else:
                existing_sw.extra = sw_extra
            print("RRF_SWEEP_RESULTS=" + json.dumps(sweep_results))

        run.status = (
            "partially_completed"
            if (quota_exhausted or remaining_skipped_quota > 0)
            else "completed"
        )
        run.completed_at = _utc_now()
        run.lock_expires_at = None
        run.completed_queries = int(
            session.scalar(
                select(func.count(func.distinct(RagEvalRetrievalResult.query_key))).where(
                    RagEvalRetrievalResult.run_id == run.id
                )
            )
            or 0
        )
        session.commit()
        print(f"RAG evaluation run {run_uid} finished with status={run.status}")
        return 0
    finally:
        emb_provider.close()
        session.close()
        dispose_engine()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python rag_eval_worker.py")
    parser.add_argument("--run-uid", default="")
    parser.add_argument("--queries-path", default="")
    parser.add_argument("--modes", default=",".join(ALLOWED_RAG_EVAL_MODES))
    parser.add_argument("--max-queries", type=int, default=0)
    parser.add_argument("--no-answers", action="store_true")
    parser.add_argument("--no-judge", action="store_true")
    parser.add_argument("--pacing-seconds", type=float, default=4.2)
    parser.add_argument("--dense-weight", type=float, default=None)
    parser.add_argument("--sparse-weight", type=float, default=None)
    parser.add_argument("--rrf-sweep", action="store_true")
    parser.add_argument("--resume-skipped", action="store_true")
    parser.add_argument("--probe-quota", action="store_true")
    parser.add_argument("--workflow-run-id", default=None)
    parser.add_argument("--notes", default="")
    parser.add_argument("--mark-status", default="", choices=("", "cancelled", "failed"))
    parser.add_argument("--mark-message", default="")
    args = parser.parse_args(argv)

    if args.mark_status and args.run_uid:
        return mark_run_terminal_status(
            args.run_uid, args.mark_status, args.mark_message or None
        )

    if not args.run_uid:
        args.run_uid = f"rageval-gha-{datetime.now(UTC).strftime('%Y%m%d-%H%M%S')}"
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    qpath = Path(args.queries_path) if args.queries_path else DEFAULT_QUERIES_PATH
    if not qpath.is_absolute():
        qpath = (Path.cwd() / qpath).resolve()
    return run_rag_evaluation(
        run_uid=args.run_uid,
        queries_path=qpath,
        modes=modes,
        max_queries=args.max_queries or None,
        with_answers=not args.no_answers,
        with_judge=not args.no_judge,
        pacing_seconds=args.pacing_seconds,
        workflow_run_id=args.workflow_run_id,
        notes=args.notes or None,
        dense_weight=args.dense_weight,
        sparse_weight=args.sparse_weight,
        rrf_sweep=args.rrf_sweep,
        resume_skipped=args.resume_skipped,
        probe_quota=args.probe_quota,
    )


if __name__ == "__main__":
    raise SystemExit(main())
