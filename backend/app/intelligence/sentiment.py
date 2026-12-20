"""Financial sentiment analysis (lightweight deterministic default + opt-in FinBERT adapter).

Important disclaimer: Sentiment measures text polarity only and is NOT a financial
prediction or trading signal. Positive news sentiment does not guarantee stock gains.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal, Protocol

SentimentLabel = Literal["positive", "negative", "neutral"]

SENTIMENT_DISCLAIMER = (
    "Sentiment reflects linguistic polarity of the analyzed text only and is not a "
    "prediction of future stock price performance or investment advice."
)

# Concise financial domain lexicon inspired by public financial sentiment research
# (Loughran-McDonald categories). Lightweight and fully deterministic (<1 MB RAM).
POSITIVE_TERMS: dict[str, float] = {
    "beat": 1.3,
    "beats": 1.3,
    "beating": 1.2,
    "boom": 1.4,
    "booming": 1.4,
    "boost": 1.1,
    "boosts": 1.1,
    "breakthrough": 1.3,
    "buyback": 0.9,
    "dividend": 0.7,
    "exceed": 1.2,
    "exceeded": 1.2,
    "exceeds": 1.2,
    "expand": 0.9,
    "expansion": 1.0,
    "gain": 1.0,
    "gains": 1.0,
    "growth": 1.1,
    "grow": 0.9,
    "grew": 1.0,
    "improve": 1.0,
    "improved": 1.0,
    "improvement": 1.0,
    "increase": 0.6,
    "jump": 1.1,
    "jumps": 1.1,
    "outperform": 1.4,
    "outperformed": 1.4,
    "profit": 0.9,
    "profitable": 1.2,
    "profitability": 1.1,
    "rally": 1.3,
    "rallies": 1.3,
    "record": 0.8,
    "recover": 1.1,
    "recovery": 1.1,
    "rebound": 1.1,
    "raise": 0.7,
    "raised": 0.8,
    "resilient": 1.1,
    "strong": 1.0,
    "stronger": 1.1,
    "surge": 1.4,
    "surged": 1.4,
    "surges": 1.4,
    "upgrade": 1.3,
    "upgraded": 1.3,
    "upside": 1.1,
}

NEGATIVE_TERMS: dict[str, float] = {
    "bankrupt": 1.8,
    "bankruptcy": 1.8,
    "collapse": 1.6,
    "collapsed": 1.6,
    "concern": 0.8,
    "concerns": 0.8,
    "contraction": 1.1,
    "crash": 1.6,
    "cut": 0.9,
    "cuts": 0.9,
    "decline": 1.1,
    "declined": 1.1,
    "declines": 1.1,
    "default": 1.7,
    "deficit": 0.9,
    "delay": 0.8,
    "delayed": 0.8,
    "downgrade": 1.3,
    "downgraded": 1.3,
    "drop": 1.0,
    "dropped": 1.0,
    "drops": 1.0,
    "fall": 0.9,
    "fell": 1.0,
    "falls": 0.9,
    "fine": 1.1,
    "fined": 1.2,
    "fraud": 1.8,
    "headwind": 1.0,
    "headwinds": 1.0,
    "investigation": 1.3,
    "lawsuit": 1.3,
    "layoff": 1.5,
    "layoffs": 1.5,
    "loss": 1.2,
    "losses": 1.2,
    "miss": 1.3,
    "missed": 1.3,
    "misses": 1.3,
    "penalty": 1.2,
    "plunge": 1.5,
    "plunged": 1.5,
    "probe": 1.1,
    "recall": 1.2,
    "recession": 1.4,
    "restructuring": 0.8,
    "risk": 0.6,
    "sanction": 1.2,
    "sanctions": 1.2,
    "shortfall": 1.3,
    "slowdown": 1.1,
    "slump": 1.4,
    "slumped": 1.4,
    "subpoena": 1.4,
    "warning": 1.1,
    "weak": 1.0,
    "weaker": 1.1,
    "weakness": 1.0,
    "writedown": 1.3,
}

NEGATIONS = frozenset({"no", "not", "never", "neither", "nor", "without", "unlikely", "denied"})
INTENSIFIERS = frozenset({"sharp", "sharply", "significant", "significantly", "major", "steep"})
HEDGES = frozenset({"may", "might", "could", "potential", "possibly", "expected", "rumored"})

_TOKEN_RE = re.compile(r"[a-z']+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class SentimentPrediction:
    """Normalized three-class sentiment output with scores summing to 1.0."""

    sentiment_label: SentimentLabel
    positive_score: float
    negative_score: float
    neutral_score: float
    confidence: float
    analysis_method: str
    model_version: str


class SentimentAnalyzer(Protocol):
    """Pluggable interface allowing future cloud/specialized sentiment backends."""

    @property
    def analysis_method(self) -> str: ...

    @property
    def model_version(self) -> str: ...

    def analyze(self, text: str) -> SentimentPrediction: ...


class LexiconFinancialSentimentAnalyzer:
    """Zero-download deterministic financial sentiment classifier (<1 MB RAM)."""

    analysis_method = "financial_lexicon"
    model_version = "finnews-lexicon-v1"

    def analyze(self, text: str) -> SentimentPrediction:
        tokens = _TOKEN_RE.findall(text.lower())
        if not tokens:
            return SentimentPrediction(
                sentiment_label="neutral",
                positive_score=0.0,
                negative_score=0.0,
                neutral_score=1.0,
                confidence=0.25,
                analysis_method=self.analysis_method,
                model_version=self.model_version,
            )

        pos_raw = 0.0
        neg_raw = 0.0
        matched_hits = 0

        for idx, token in enumerate(tokens):
            window_start = max(0, idx - 3)
            prev_window = tokens[window_start:idx]
            negated = any(word in NEGATIONS for word in prev_window)
            multiplier = 1.0
            if any(word in INTENSIFIERS for word in prev_window):
                multiplier *= 1.25
            if any(word in HEDGES for word in prev_window):
                multiplier *= 0.8

            if token in POSITIVE_TERMS:
                weight = POSITIVE_TERMS[token] * multiplier
                matched_hits += 1
                if negated:
                    neg_raw += weight * 0.85
                else:
                    pos_raw += weight
            elif token in NEGATIVE_TERMS:
                weight = NEGATIVE_TERMS[token] * multiplier
                matched_hits += 1
                if negated:
                    pos_raw += weight * 0.6
                else:
                    neg_raw += weight

        # Baseline neutral mass keeps sparse/short headlines conservative.
        neutral_mass = 1.5 if len(tokens) < 12 else 2.2
        total = pos_raw + neg_raw + neutral_mass
        pos_score = round(pos_raw / total, 4)
        neg_score = round(neg_raw / total, 4)
        neu_score = round(max(0.0, 1.0 - pos_score - neg_score), 4)

        margin = abs(pos_raw - neg_raw)
        if pos_raw > neg_raw and (pos_score - neg_score) >= 0.08 and margin >= 0.7:
            label: SentimentLabel = "positive"
            confidence = min(0.95, 0.45 + (pos_score * 0.5) + min(0.15, matched_hits * 0.03))
        elif neg_raw > pos_raw and (neg_score - pos_score) >= 0.08 and margin >= 0.7:
            label = "negative"
            confidence = min(0.95, 0.45 + (neg_score * 0.5) + min(0.15, matched_hits * 0.03))
        else:
            label = "neutral"
            confidence = min(0.90, 0.40 + (neu_score * 0.4))

        return SentimentPrediction(
            sentiment_label=label,
            positive_score=pos_score,
            negative_score=neg_score,
            neutral_score=neu_score,
            confidence=round(max(0.1, min(1.0, confidence)), 4),
            analysis_method=self.analysis_method,
            model_version=self.model_version,
        )


def extract_company_context(text: str, company_terms: list[str], *, max_chars: int = 800) -> str:
    """Select sentences mentioning a company so sentiment reflects entity context."""
    cleaned_terms = [term.strip().lower() for term in company_terms if term.strip()]
    if not cleaned_terms or not text.strip():
        return text[:max_chars]

    sentences = _SENTENCE_SPLIT_RE.split(text.strip())
    matched = [
        sent for sent in sentences if any(term in sent.lower() for term in cleaned_terms)
    ]
    if not matched:
        return text[:max_chars]
    return " ".join(matched)[:max_chars]


class FinBertSentimentAdapter:
    """Optional opt-in adapter for ProsusAI/finbert (Apache-2.0).

    Not bundled in requirements.txt because PyTorch + ~440 MB weights exceed free-tier
    512 MB RAM limits (e.g. Render Free). Enable only on larger workers where
    `transformers` and `torch` are intentionally installed.
    """

    analysis_method = "finbert_classifier"
    model_version = "ProsusAI/finbert"

    def __init__(self) -> None:
        try:
            from transformers import pipeline  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "Optional FinBERT dependencies ('transformers', 'torch') are not installed. "
                "Use SENTIMENT_BACKEND=lexicon for zero-cost free-tier deployments."
            ) from exc
        self._pipe = pipeline("sentiment-analysis", model=self.model_version, top_k=None)

    def analyze(self, text: str) -> SentimentPrediction:
        truncated = text.strip()[:1200]
        if not truncated:
            return LexiconFinancialSentimentAnalyzer().analyze("")
        raw_scores = self._pipe(truncated)[0]
        scores = {str(item["label"]).lower(): float(item["score"]) for item in raw_scores}
        pos = round(scores.get("positive", 0.0), 4)
        neg = round(scores.get("negative", 0.0), 4)
        neu = round(max(0.0, 1.0 - pos - neg), 4)
        label_str = max(
            (("positive", pos), ("negative", neg), ("neutral", neu)),
            key=lambda pair: pair[1],
        )[0]
        confidence = round(max(pos, neg, neu), 4)
        return SentimentPrediction(
            sentiment_label=label_str,  # type: ignore[arg-type]
            positive_score=pos,
            negative_score=neg,
            neutral_score=neu,
            confidence=confidence,
            analysis_method=self.analysis_method,
            model_version=self.model_version,
        )


def build_sentiment_analyzer(backend: str = "lexicon") -> SentimentAnalyzer:
    """Instantiate the configured sentiment analyzer (defaults to lightweight lexicon)."""
    normalized = backend.strip().lower()
    if normalized == "finbert":
        return FinBertSentimentAdapter()
    return LexiconFinancialSentimentAnalyzer()
