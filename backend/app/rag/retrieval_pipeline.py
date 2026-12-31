"""Multi-stage Advanced RAG retrieval, evidence, contradiction, and citation pipeline.

Does NOT generate natural-language LLM answers. Cloud LLM synthesis belongs to Phase 6.
"""

from __future__ import annotations

import re
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.knowledge.bm25_index import tokenize_bm25
from app.knowledge.embeddings.base import BaseEmbeddingProvider
from app.knowledge.retrieval.hybrid import fuse_rrf, search_hybrid
from app.knowledge.retrieval.schemas import RankedChunkHit, RetrievalFilters
from app.models.data_source import DataSource
from app.models.document import Document
from app.models.intelligence import DocumentEntity, Event, EventDocument
from app.rag.citations.validator import (
    CitationInput,
    CitationValidationReport,
    validate_citations,
)
from app.rag.evidence.contradictions import (
    ClaimDocument,
    ContradictionCandidate,
    detect_contradictions,
)
from app.rag.evidence.corroboration import CorroborationAssessment, assess_corroboration
from app.rag.evidence.selector import SelectedEvidenceItem, select_evidence
from app.rag.evidence.sufficiency import SufficiencyAssessment, assess_evidence_sufficiency
from app.rag.observability import StageTimings, global_rag_metrics
from app.rag.query_understanding.rrf_weights import select_dynamic_rrf_weights
from app.rag.query_understanding.service import PreparedAdvancedQuery, understand_query
from app.rag.query_understanding.temporal import TemporalExpression
from app.rag.reranking.reranker import CandidateContext, RerankedCandidate, rerank_candidates
from app.rag.reranking.weights import RerankWeights


@dataclass
class RagPipelineResult:
    """Complete structured output from the Phase 5 RAG evidence pipeline."""

    query_understanding: PreparedAdvancedQuery
    retrieval_mode: str
    degraded: bool
    degraded_reason: str | None
    candidate_count: int
    reranked_candidates: list[RerankedCandidate] = field(default_factory=list)
    selected_evidence: list[SelectedEvidenceItem] = field(default_factory=list)
    corroboration: CorroborationAssessment | None = None
    contradictions: list[ContradictionCandidate] = field(default_factory=list)
    citation_validation: CitationValidationReport | None = None
    sufficiency: SufficiencyAssessment | None = None
    timings: StageTimings = field(default_factory=StageTimings)
    selected_rrf_weights: tuple[float, float] = (1.0, 1.0)
    rrf_weight_reason: str = "balanced_default"


def _enrich_candidate_contexts(
    session: Session,
    hits: list[RankedChunkHit],
    subquery_map: dict[int, list[str]],
) -> dict[int, CandidateContext]:
    if not hits:
        return {}

    doc_ids = list({h.provenance.document_id for h in hits})

    # Company links per document.
    doc_companies: dict[int, list[int]] = {}
    doc_primary_company: dict[int, int] = {}
    for did, cid, is_primary in session.execute(
        select(
            DocumentEntity.document_id,
            DocumentEntity.company_id,
            DocumentEntity.is_primary_company,
        ).where(
            DocumentEntity.document_id.in_(doc_ids),
            DocumentEntity.resolution_status == "resolved",
            DocumentEntity.company_id.is_not(None),
        )
    ).all():
        if cid is None:
            continue
        doc_id_i = int(did)
        comp_id_i = int(cid)
        doc_companies.setdefault(doc_id_i, []).append(comp_id_i)
        if is_primary:
            doc_primary_company[doc_id_i] = comp_id_i

    # Event & syndication links per document.
    # Mark a document as syndicated_duplicate ONLY when a non-syndicated peer or
    # another document sharing the same event_id actually exists in the candidate set
    # (prevents orphan rows from penalizing/evicting the sole surviving report).
    doc_event_ids: dict[int, list[int]] = {}
    doc_event_types: dict[int, list[str]] = {}
    raw_syndicated_events: dict[int, set[int]] = {}
    event_candidate_docs: dict[int, set[int]] = {}
    event_has_primary: dict[int, bool] = {}
    doc_rel: dict[int, str] = {}
    for did, eid, etype, rel_type in session.execute(
        select(
            EventDocument.document_id,
            Event.id,
            Event.event_type,
            EventDocument.relationship_type,
        )
        .join(Event, EventDocument.event_id == Event.id)
        .where(EventDocument.document_id.in_(doc_ids))
    ).all():
        doc_id_i = int(did)
        evt_id_i = int(eid)
        rel_str = str(rel_type)
        doc_event_ids.setdefault(doc_id_i, []).append(evt_id_i)
        doc_event_types.setdefault(doc_id_i, []).append(str(etype))
        event_candidate_docs.setdefault(evt_id_i, set()).add(doc_id_i)
        if rel_str == "syndicated_duplicate":
            raw_syndicated_events.setdefault(doc_id_i, set()).add(evt_id_i)
        else:
            event_has_primary[evt_id_i] = True
        doc_rel.setdefault(doc_id_i, rel_str)

    doc_syndicated: dict[int, bool] = {
        did: any(
            len(event_candidate_docs.get(eid, set())) >= 2 and event_has_primary.get(eid, False)
            for eid in eids
        )
        for did, eids in raw_syndicated_events.items()
    }

    # Source provider type per document.
    doc_source_type: dict[int, str] = {
        int(did): str(ptype)
        for did, ptype in session.execute(
            select(Document.id, DataSource.provider_type)
            .join(DataSource, Document.source_id == DataSource.id)
            .where(Document.id.in_(doc_ids))
        ).all()
    }

    contexts: dict[int, CandidateContext] = {}
    for hit in hits:
        cid = hit.provenance.chunk_id
        did = hit.provenance.document_id
        contexts[cid] = CandidateContext(
            company_ids=tuple(sorted(set(doc_companies.get(did, [])))),
            primary_company_id=doc_primary_company.get(did),
            event_ids=tuple(sorted(set(doc_event_ids.get(did, [])))),
            event_types=tuple(sorted(set(doc_event_types.get(did, [])))),
            is_likely_syndicated=doc_syndicated.get(did, False),
            event_relationship=doc_rel.get(did),
            source_type=doc_source_type.get(did, "rss"),
            matched_subqueries=tuple(subquery_map.get(cid, [])),
        )
    return contexts


_YEAR_TOKEN_RE = re.compile(r"^(?:19|20)\d{2}$")

_PROMPT_INJECTION_RE = re.compile(
    r"\b(?:ignore|disregard|forget)\s+(?:all\s+|any\s+)?(?:previous|prior|above)\s+"
    r"(?:instructions|prompts?|rules?)\b"
    r"|\boverride\s+(?:all\s+)?(?:previous\s+|system\s+)?instructions\b"
    r"|\bsystem\s+prompt\b",
    re.IGNORECASE,
)

_DETAIL_DEMAND_RE = re.compile(
    r"\b(?:exact\s+(?:[a-z0-9]+\s+){0,3}"
    r"(?:dollar|total|rupee|amount|figure|number|loss|income|margin|revenue|profit|shipments?|eps|ebitda|flow)|"
    r"how\s+much|"
    r"research\s+and\s+development|r&d|"
    r"eps|earnings\s+per\s+share|ebitda|ebit|"
    r"operating\s+(?:margin|loss|income|cash\s+flow)|profit\s+margin|"
    r"net\s+(?:margin|loss|income|profit)|gross\s+(?:margin|profit)|"
    r"free\s+cash\s+flow|cash\s+flow|"
    r"net\s+interest\s+(?:income|margin)|nim|"
    r"return\s+on\s+(?:equity|assets)|roe|roa|book\s+value|"
    r"cet1\s+ratio|tier\s+1\s+capital|"
    r"unit\s+shipments?|shipments?|subscriber\s+count|dividend\s+per\s+share|"
    r"net\s+charge[\s-]?offs?(?:\s+rate)?|charge[\s-]?offs?(?:\s+rate)?|"
    r"loan\s+loss\s+provisions?|credit\s+loss\s+provisions?|"
    r"provisions?\s+for\s+(?:credit|loan)\s+losses?|"
    r"delinquency\s+rate|loss\s+ratio|credit\s+losses?|loan\s+losses?|"
    r"attrition(?:\s+rate)?|employee\s+turnover|turnover\s+rate|"
    r"headcount|employee\s+count|workforce\s+size|utilization\s+rate|churn\s+rate|"
    r"retail\s+store\s+revenue|revenue\s+in|"
    r"transaction\s+volume|capex|capital\s+expenditure|"
    r"quote\s+what|direct\s+quote|said\s+about|transcript)\b",
    re.IGNORECASE,
)

_FISCAL_TOKEN_RE = re.compile(
    r"^(?:fy\s*(?:19|20)?\d{2}|q[1-4](?:\s*(?:19|20)?\d{2})?)$",
    re.IGNORECASE,
)
_STRICT_ACRONYM_SKIP = frozenset(
    {
        "sec", "rbi", "sebi", "fed", "ecb", "bis", "boe", "fomc", "nbfc", "faz",
        "llc", "ltd", "inc", "usa", "uk", "eu", "adr", "gdp", "cpi", "ipo",
        "eps", "ebit", "ebitda", "roe", "roa", "nim", "cet1", "etf", "uli",
        "pcaob", "msmes", "obpps", "pra", "fca", "sar", "aws",
    }
)


def _fold_ascii(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").lower()

# Extract explicit structured issue/amendment dates on undated docs (e.g. SEBI RSS):
# "[Last amended on December 29, 2026]" — NEVER bare title years like "Regulations, 2019".
_STRUCTURED_DOC_DATE_RE = re.compile(
    r"(?:\[last\s+amended\s+on\s+|dated\s+)"
    r"([A-Za-z]+\s+\d{1,2},?\s+20\d{2})\]?",
    re.IGNORECASE,
)

_PROPER_NOUN_TOKEN_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9&-]{3,}\b")
_SENTENCE_COMMON_SKIP = frozenset(
    {
        "sec", "rbi", "sebi", "fed", "ecb", "bis", "boe", "fomc", "nbfc", "faz",
        "form", "inc", "corp", "llc", "ltd", "india", "indian", "us", "usa", "uk",
        "eurozone", "european", "american", "global", "national", "central", "federal",
        "reserve", "board", "bank", "banks", "banking", "financial", "policy", "news",
        "report", "reports", "filing", "filings", "latest", "recent", "summary",
        "summarize", "compare", "updates", "update", "press", "release", "releases",
        "notifications", "notification", "minutes", "directions", "amendment",
        "draft", "public", "comments", "comment", "standards", "advisory", "panel",
        "digital", "channels", "rural", "companies", "company", "big", "tech",
        "dollar", "million", "billion", "crores", "crore", "rupee", "percent",
        "percentage", "january", "february", "march", "april", "may", "june", "july",
        "august", "september", "october", "november", "december",
        "what", "when", "where", "which", "who", "whom", "whose", "why", "how",
        "did", "does", "done", "was", "were", "are", "ignore", "quote", "about",
        "from", "with", "into", "over", "after", "before", "under", "between",
        "announced", "submitted", "released", "approved", "approve", "charges",
        "retail", "store", "revenue", "margin", "operating", "cloud", "profit",
        "net", "exact", "total", "volume", "transaction", "capital", "expenditure",
        "research", "development", "wage", "growth", "interview", "interviews",
        "leadership", "executive", "scheme", "fraud", "market", "markets",
        "structure", "rules", "enforcement", "decision", "rate", "repo", "hike",
        "interest", "artificial", "intelligence", "supply", "disruptions",
        "order", "protection", "restrictions", "equity", "buffer", "deadlines",
        "extended", "online", "stock", "pumping", "regulator", "action",
        "village", "agricultural", "cooperative", "lenders", "defaulter",
        "recovery", "certificate", "branch", "closure", "proposal", "fixed",
        "thresholds", "current", "fiscal", "audited", "spot", "table", "drop",
    }
)


def _detect_prompt_injection(query: str) -> bool:
    return bool(_PROMPT_INJECTION_RE.search(query))


def _extract_structured_title_date(title: str) -> datetime | None:
    """Parse an explicit amendment/issue full date from title when published_at is NULL."""
    match = _STRUCTURED_DOC_DATE_RE.search(title)
    if not match:
        return None
    raw = match.group(1).replace(",", " ")
    raw = " ".join(raw.split())
    for fmt in ("%B %d %Y", "%b %d %Y"):
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


def _check_missing_temporal_window(
    temporal: TemporalExpression,
    selected: list[SelectedEvidenceItem],
    *,
    reference_time: datetime | None = None,
) -> str | None:
    if (
        not temporal.is_explicit_calendar_window
        or temporal.since is None
        or temporal.until is None
        or not selected
    ):
        return None
    now = reference_time.astimezone(UTC) if reference_time else datetime.now(UTC)
    pad_since = temporal.since - timedelta(days=31)
    pad_until = temporal.until + timedelta(days=31)
    is_far_future_year = (
        bool(temporal.period_label)
        and str(temporal.period_label).startswith("year_")
        and temporal.since.year >= now.year + 2
    )
    target_year = str(temporal.since.year)
    for item in selected:
        pub = item.published_at
        if isinstance(pub, datetime):
            pub_utc = pub.replace(tzinfo=UTC) if pub.tzinfo is None else pub.astimezone(UTC)
            if pad_since <= pub_utc <= pad_until:
                return None
        else:
            # Undated records (e.g. SEBI RSS): inspect ONLY structured amendment/issue dates,
            # never historical regulation names like "Regulations, 2019".
            amended_dt = _extract_structured_title_date(item.title)
            if amended_dt is not None and pad_since <= amended_dt <= pad_until:
                return None
        # For far-future forecast/horizon years (e.g. 2030+), allow ONLY if the chunk
        # explicitly mentions that exact future year (e.g. a real 2030 policy target).
        if is_far_future_year and target_year in f"{item.title} {item.chunk_text}":
            return None
    return temporal.period_label


def _is_metadata_only_detail_trap(
    query: str,
    selected: list[SelectedEvidenceItem],
) -> bool:
    if not selected or not _DETAIL_DEMAND_RE.search(query):
        return False
    # Check whether any non-metadata-only chunk matches the query's specific terms.
    detail_terms = [
        t
        for t in dict.fromkeys(tokenize_bm25(query))
        if not _YEAR_TOKEN_RE.match(t) and t not in _SENTENCE_COMMON_SKIP and len(t) >= 3
    ]
    non_meta = [item for item in selected if item.source_completeness != "metadata_only"]
    has_meta = any(item.source_completeness == "metadata_only" for item in selected)
    if not non_meta:
        return True
    if not has_meta or not detail_terms:
        return False
    # If metadata-only doc matches the query topic better than any snippet/full-text doc,
    # it is a classic metadata-only trap (e.g., FAZ interview title, RBI ULI podcast title).
    meta_tokens: set[str] = set()
    for item in selected:
        if item.source_completeness == "metadata_only":
            meta_tokens.update(tokenize_bm25(f"{item.title} {item.chunk_text}"))
    non_meta_tokens: set[str] = set()
    for item in non_meta:
        non_meta_tokens.update(tokenize_bm25(f"{item.title} {item.chunk_text}"))
    meta_only_hits = [t for t in detail_terms if t in meta_tokens and t not in non_meta_tokens]
    return bool(meta_only_hits)


def _find_missing_key_subjects(
    query: str,
    selected: list[SelectedEvidenceItem],
) -> tuple[str, ...]:
    if not selected:
        return ()
    evidence_folded = _fold_ascii(
        " ".join(f"{item.title} {item.chunk_text}" for item in selected)
    )
    missing: list[str] = []
    seen_low: set[str] = set()
    words = list(_PROPER_NOUN_TOKEN_RE.finditer(query))
    for idx, match in enumerate(words):
        raw = match.group(0)
        low = _fold_ascii(raw)
        if (
            low in _SENTENCE_COMMON_SKIP
            or _YEAR_TOKEN_RE.match(low)
            or _FISCAL_TOKEN_RE.match(low)
        ):
            continue
        # Require explicit capitalization (mid-sentence proper noun / brand / ticker-like word)
        # OR distinctive non-ASCII / camelCase brand styling (e.g., SpaceX, ZetaMars, Dogecoin).
        is_mid_cap = raw[0].isupper() and idx > 0
        is_camel_brand = any(ch.isupper() for ch in raw[1:]) and raw[0].isupper()
        if not (is_mid_cap or is_camel_brand):
            continue
        if low not in evidence_folded and low not in seen_low:
            seen_low.add(low)
            missing.append(raw)
    return tuple(missing)


def _filter_strict_missing_entities(missing_subjects: tuple[str, ...]) -> tuple[str, ...]:
    """Identify all-caps company acronyms (e.g. ICICI) or CamelCase brands (e.g. SpaceX)."""
    strict: list[str] = []
    for raw in missing_subjects:
        low = _fold_ascii(raw)
        if low in _STRICT_ACRONYM_SKIP:
            continue
        letters = [ch for ch in raw if ch.isalpha()]
        is_all_caps_entity = len(letters) >= 3 and all(ch.isupper() for ch in letters)
        is_camel_brand = (
            raw[0].isupper()
            and any(ch.islower() for ch in raw[1:])
            and any(ch.isupper() for ch in raw[1:])
        )
        if is_all_caps_entity or is_camel_brand:
            strict.append(raw)
    return tuple(strict)


def _compute_query_term_overlap(
    query: str,
    selected: list[SelectedEvidenceItem],
) -> float | None:
    """Measure non-year query token coverage against selected evidence titles and text."""
    if not selected:
        return 0.0
    query_tokens = [t for t in dict.fromkeys(tokenize_bm25(query)) if not _YEAR_TOKEN_RE.match(t)]
    if not query_tokens:
        return None
    evidence_tokens: set[str] = set()
    for item in selected:
        evidence_tokens.update(tokenize_bm25(f"{item.title} {item.chunk_text}"))
    matched = sum(1 for tok in query_tokens if tok in evidence_tokens)
    return round(matched / len(query_tokens), 4)


def run_rag_pipeline(
    session: Session,
    *,
    query: str,
    embedding_provider: BaseEmbeddingProvider | None = None,
    query_vector: list[float] | None = None,
    expected_dimensions: int | None = None,
    embedding_model: str | None = None,
    explicit_filters: RetrievalFilters | None = None,
    candidate_k: int = 25,
    evidence_limit: int = 8,
    max_chunks_per_document: int = 2,
    rrf_k: int = 60,
    dense_weight: float = 1.0,
    sparse_weight: float = 1.0,
    dynamic_rrf: bool = False,
    bm25_k1: float = 1.5,
    bm25_b: float = 0.75,
    max_subqueries: int = 4,
    recent_days: int = 14,
    weights: RerankWeights | None = None,
    reference_time: datetime | None = None,
    apply_inferred_company_filter: bool = False,
) -> RagPipelineResult:
    """Execute the full deterministic Phase 5 RAG evidence & citation pipeline."""
    total_start = time.perf_counter()
    timings = StageTimings()

    # Stage 1: Query understanding, entity/temporal parsing, decomposition.
    t0 = time.perf_counter()
    prepared = understand_query(
        session,
        query,
        explicit_filters=explicit_filters,
        reference_time=reference_time,
        recent_days=recent_days,
        max_subqueries=max_subqueries,
        apply_inferred_company_filter=apply_inferred_company_filter,
    )
    timings.query_preparation_ms = round((time.perf_counter() - t0) * 1000, 2)

    if dynamic_rrf:
        rrf_decision = select_dynamic_rrf_weights(
            query,
            resolved_company_ids=prepared.resolved_company_ids,
            resolved_tickers=prepared.resolved_tickers,
            temporal=prepared.temporal,
            base_dense_weight=dense_weight,
            base_sparse_weight=sparse_weight,
        )
        eff_dense_w = rrf_decision.dense_weight
        eff_sparse_w = rrf_decision.sparse_weight
        rrf_reason = rrf_decision.reason
    else:
        eff_dense_w = dense_weight
        eff_sparse_w = sparse_weight
        rrf_reason = "static_configured"

    # Stages 2–5: Multi-subquery hybrid retrieval + cross-subquery RRF fusion.
    t_ret = time.perf_counter()
    subquery_map: dict[int, list[str]] = {}
    all_dense_hits: list[RankedChunkHit] = []
    all_sparse_hits: list[RankedChunkHit] = []
    degraded = False
    degraded_reasons: list[str] = []
    modes: list[str] = []

    subqueries = prepared.subqueries or ()
    dense_ms_acc = 0.0
    sparse_ms_acc = 0.0
    norm_orig_query = query.strip().lower()
    primary_dense_hits: list[RankedChunkHit] = []
    primary_sparse_hits: list[RankedChunkHit] = []

    # Per-call embedding cache prevents redundant remote Gemini embedding API calls
    # across identical subquery texts or when caller already computed query_vector.
    embed_cache: dict[str, list[float]] = {}
    eff_dims = expected_dimensions or (
        embedding_provider.dimensions if embedding_provider is not None else None
    )
    eff_model = embedding_model or (
        embedding_provider.model_name if embedding_provider is not None else None
    )
    if query_vector is not None and eff_dims is not None:
        embed_cache[query.strip().lower()] = query_vector

    for sq in subqueries:
        sq_filters = prepared.merged_filters
        if sq.company_id is not None and not sq_filters.company_ids:
            sq_filters = RetrievalFilters(
                company_ids=(sq.company_id,),
                event_types=sq_filters.event_types,
                source_names=sq_filters.source_names,
                publishers=sq_filters.publishers,
                since=sq_filters.since,
                until=sq_filters.until,
                content_types=sq_filters.content_types,
            )

        sq_key = sq.query_text.strip().lower()
        sq_vec = embed_cache.get(sq_key)
        if sq_vec is None and embedding_provider is not None:
            configured, _ = embedding_provider.is_configured()
            if configured:
                try:
                    sq_vec = embedding_provider.embed_text(sq.query_text)
                    embed_cache[sq_key] = sq_vec
                except Exception:
                    sq_vec = None

        res = search_hybrid(
            session,
            query=sq.query_text,
            embedding_provider=embedding_provider if sq_vec is None else None,
            query_vector=sq_vec,
            expected_dimensions=eff_dims if sq_vec is not None else None,
            embedding_model=eff_model,
            top_k=candidate_k,
            dense_candidates=candidate_k,
            sparse_candidates=candidate_k,
            rrf_k=rrf_k,
            dense_weight=eff_dense_w,
            sparse_weight=eff_sparse_w,
            bm25_k1=bm25_k1,
            bm25_b=bm25_b,
            filters=sq_filters,
        )
        modes.append(res.mode)
        if res.degraded:
            degraded = True
            if res.degraded_reason and res.degraded_reason not in degraded_reasons:
                degraded_reasons.append(res.degraded_reason)

        # Record true per-modality latency from hybrid backend metadata when available.
        dense_backend = res.backend_info.get("dense_backend")
        sparse_backend = res.backend_info.get("sparse_backend")
        dense_lat = (
            float(res.backend_info["dense_latency_ms"])
            if res.backend_info.get("dense_latency_ms") is not None
            else (float(res.latency_ms) if dense_backend and not sparse_backend else 0.0)
        )
        sparse_lat = (
            float(res.backend_info["sparse_latency_ms"])
            if res.backend_info.get("sparse_latency_ms") is not None
            else (float(res.latency_ms) if sparse_backend and not dense_backend else 0.0)
        )
        dense_ms_acc += dense_lat
        sparse_ms_acc += sparse_lat

        is_primary_sq = sq.query_text.strip().lower() == norm_orig_query
        for hit in res.hits:
            cid = hit.provenance.chunk_id
            subquery_map.setdefault(cid, []).append(sq.subquery_id)
            if hit.dense_score is not None:
                if is_primary_sq:
                    primary_dense_hits.append(hit)
                all_dense_hits.append(hit)
            if hit.sparse_score is not None:
                if is_primary_sq:
                    primary_sparse_hits.append(hit)
                all_sparse_hits.append(hit)

    t_fuse = time.perf_counter()
    # Deduplicate hits keeping highest component score per chunk.
    # When the original query itself returned hits and no multi-company fanout is active,
    # prefer primary rankings so generic child-aspect subqueries (e.g., "regulatory
    # developments") cannot overwrite entity/form-type precision via outlier BM25 scores.
    use_primary_only = (
        len(prepared.resolved_company_ids) <= 1
        and (bool(primary_dense_hits) or bool(primary_sparse_hits))
    )
    eff_dense_hits = primary_dense_hits if use_primary_only else all_dense_hits
    eff_sparse_hits = primary_sparse_hits if use_primary_only else all_sparse_hits

    best_dense: dict[int, RankedChunkHit] = {}
    for h in eff_dense_hits:
        prev = best_dense.get(h.provenance.chunk_id)
        if prev is None or (h.dense_score or 0.0) > (prev.dense_score or 0.0):
            best_dense[h.provenance.chunk_id] = h
    best_sparse: dict[int, RankedChunkHit] = {}
    for h in eff_sparse_hits:
        prev = best_sparse.get(h.provenance.chunk_id)
        if prev is None or (h.sparse_score or 0.0) > (prev.sparse_score or 0.0):
            best_sparse[h.provenance.chunk_id] = h

    dense_ranked = sorted(
        best_dense.values(), key=lambda x: (-(x.dense_score or 0.0), x.provenance.chunk_id)
    )
    sparse_ranked = sorted(
        best_sparse.values(), key=lambda x: (-(x.sparse_score or 0.0), x.provenance.chunk_id)
    )
    if dense_ranked and sparse_ranked:
        fused_hits = fuse_rrf(
            dense_hits=dense_ranked,
            sparse_hits=sparse_ranked,
            rrf_k=rrf_k,
            top_k=candidate_k,
            dense_weight=eff_dense_w,
            sparse_weight=eff_sparse_w,
        )
        retrieval_mode = "hybrid_rrf"
    elif dense_ranked:
        fused_hits = dense_ranked[:candidate_k]
        retrieval_mode = "dense_only_fallback" if degraded else "dense"
    elif sparse_ranked:
        fused_hits = sparse_ranked[:candidate_k]
        retrieval_mode = "sparse_only_fallback" if degraded else "sparse_bm25"
    else:
        fused_hits = []
        retrieval_mode = (
            "unavailable"
            if all(m == "unavailable" for m in modes) and modes
            else (modes[0] if modes else "sparse_only_fallback")
        )

    timings.dense_retrieval_ms = round(dense_ms_acc, 2)
    timings.sparse_retrieval_ms = round(
        sparse_ms_acc if sparse_ms_acc > 0 else (t_fuse - t_ret) * 1000, 2
    )
    timings.fusion_ms = round((time.perf_counter() - t_fuse) * 1000, 2)

    # Stage 6–7: Context enrichment + explainable deterministic reranking.
    t_rank = time.perf_counter()
    contexts = _enrich_candidate_contexts(session, fused_hits, subquery_map)
    explicit_bounds: tuple[datetime, datetime] | None = None
    if (
        prepared.temporal.is_explicit_calendar_window
        and prepared.temporal.since is not None
        and prepared.temporal.until is not None
    ):
        explicit_bounds = (prepared.temporal.since, prepared.temporal.until)

    reranked = rerank_candidates(
        hits=fused_hits,
        contexts=contexts,
        query_company_ids=prepared.resolved_company_ids,
        query_tickers=prepared.resolved_tickers,
        query_event_types=prepared.detected_event_types,
        weights=weights,
        reference_time=reference_time,
        skip_recency_boost=prepared.temporal.is_explicit_calendar_window,
        soft_recency_boost=prepared.temporal.is_soft_recency,
        explicit_temporal_bounds=explicit_bounds,
    )
    timings.reranking_ms = round((time.perf_counter() - t_rank) * 1000, 2)

    # Stage 8: Cross-document contradiction detection (before selection so dissent is kept).
    t_con = time.perf_counter()
    claim_docs = [
        ClaimDocument(
            document_id=c.hit.provenance.document_id,
            chunk_id=c.hit.provenance.chunk_id,
            publisher=c.hit.provenance.publisher,
            published_at=c.hit.provenance.published_at,
            text=c.hit.provenance.chunk_text,
            company_ids=c.context.company_ids,
        )
        for c in reranked[: max(evidence_limit * 2, 12)]
    ]
    contradictions = detect_contradictions(claim_docs)
    timings.contradiction_detection_ms = round((time.perf_counter() - t_con) * 1000, 2)

    # Stage 9: Diverse, coverage-aware evidence selection + corroboration.
    t_ev = time.perf_counter()
    selected = select_evidence(
        candidates=reranked,
        evidence_limit=evidence_limit,
        max_chunks_per_document=max_chunks_per_document,
        required_company_ids=prepared.resolved_company_ids,
        contradictions=contradictions,
    )
    selected_chunk_ids = {item.chunk_id for item in selected}
    corroboration = assess_corroboration(
        [c for c in reranked if c.hit.provenance.chunk_id in selected_chunk_ids]
    )
    timings.evidence_selection_ms = round((time.perf_counter() - t_ev) * 1000, 2)

    # Stage 10: Strict citation validation + sufficiency assessment.
    t_cit = time.perf_counter()
    citation_inputs = [
        CitationInput(
            citation_id=f"cit-{idx}",
            document_id=item.document_id,
            chunk_id=item.chunk_id,
            source_url=item.original_url,
            content_type=item.content_type,
        )
        for idx, item in enumerate(selected, start=1)
    ]
    citation_report = validate_citations(session, citation_inputs)
    timings.citation_validation_ms = round((time.perf_counter() - t_cit) * 1000, 2)

    covered_company_ids = tuple(sorted({cid for item in selected for cid in item.company_ids}))
    metadata_only_fraction = (
        sum(1 for item in selected if item.source_completeness == "metadata_only") / len(selected)
        if selected
        else 0.0
    )
    has_pot_contra = any(c.label == "potential_contradiction" for c in contradictions)
    dense_scores = [item.dense_score for item in selected if item.dense_score is not None]
    best_dense_score = max(dense_scores) if dense_scores else None
    has_lexical_match = any(
        item.sparse_score is not None and item.sparse_score > 0 for item in selected
    )
    matched_query_term_ratio = _compute_query_term_overlap(query, selected)
    prompt_injection_detected = _detect_prompt_injection(query)
    missing_temporal_window = _check_missing_temporal_window(
        prepared.temporal, selected, reference_time=reference_time
    )
    metadata_only_detail_trap = _is_metadata_only_detail_trap(query, selected)
    missing_key_subjects = _find_missing_key_subjects(query, selected)
    missing_strict_entities = _filter_strict_missing_entities(missing_key_subjects)
    sufficiency = assess_evidence_sufficiency(
        retrieval_unavailable=(retrieval_mode == "unavailable"),
        selected_count=len(selected),
        valid_citation_count=citation_report.valid_count,
        distinct_publishers=corroboration.distinct_publishers,
        top_rerank_score=selected[0].rerank_score if selected else 0.0,
        required_company_ids=prepared.resolved_company_ids,
        covered_company_ids=covered_company_ids,
        has_potential_contradictions=has_pot_contra,
        metadata_only_fraction=metadata_only_fraction,
        degraded=degraded,
        best_dense_score=best_dense_score,
        has_lexical_match=has_lexical_match,
        matched_query_term_ratio=matched_query_term_ratio,
        prompt_injection_detected=prompt_injection_detected,
        missing_temporal_window=missing_temporal_window,
        metadata_only_detail_trap=metadata_only_detail_trap,
        missing_key_subjects=missing_key_subjects,
        missing_strict_entities=missing_strict_entities,
    )

    timings.total_ms = round((time.perf_counter() - total_start) * 1000, 2)
    global_rag_metrics.record(
        total_ms=timings.total_ms,
        candidate_count=len(fused_hits),
        selected_count=len(selected),
        degraded=degraded,
        errored=(retrieval_mode == "unavailable"),
    )

    return RagPipelineResult(
        query_understanding=prepared,
        retrieval_mode=retrieval_mode,
        degraded=degraded,
        degraded_reason="; ".join(degraded_reasons) if degraded_reasons else None,
        candidate_count=len(fused_hits),
        reranked_candidates=reranked,
        selected_evidence=selected,
        corroboration=corroboration,
        contradictions=contradictions,
        citation_validation=citation_report,
        sufficiency=sufficiency,
        timings=timings,
        selected_rrf_weights=(eff_dense_w, eff_sparse_w),
        rrf_weight_reason=rrf_reason,
    )
