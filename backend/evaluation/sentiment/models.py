"""Standardized adapters for Phase 16 financial sentiment model benchmarking."""

from __future__ import annotations

import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

# Allow importing existing FinNews backend lexicon baseline without modifying prod code.
_BACKEND_DIR = str(Path(__file__).resolve().parents[2])
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from app.intelligence.sentiment import LexiconFinancialSentimentAnalyzer  # noqa: E402

CANONICAL_LABELS = ("positive", "negative", "neutral")

# Explicit verified Hugging Face config.json label mappings (2026-12-29).
HF_MODEL_SPECS: dict[str, dict[str, Any]] = {
    "prosus_finbert": {
        "hf_id": "ProsusAI/finbert",
        "display_name": "ProsusAI FinBERT",
        "license": "cc-by-nc-sa-4.0",
        "max_tokens": 512,
        "three_class": True,
        "label_map": {"positive": "positive", "negative": "negative", "neutral": "neutral"},
        "fpb_overlap_risk": True,
    },
    "finbert_tone": {
        "hf_id": "yiyanghkust/finbert-tone",
        "display_name": "FinBERT Tone",
        "license": "not_listed_in_cardData (see repo)",
        "max_tokens": 512,
        "three_class": True,
        "label_map": {"neutral": "neutral", "positive": "positive", "negative": "negative"},
        "fpb_overlap_risk": False,
    },
    "cardiff_roberta": {
        "hf_id": "cardiffnlp/twitter-roberta-base-sentiment-latest",
        "display_name": "CardiffNLP RoBERTa",
        "license": "cc-by-4.0",
        "max_tokens": 512,
        "three_class": True,
        "label_map": {"negative": "negative", "neutral": "neutral", "positive": "positive"},
        "fpb_overlap_risk": False,
    },
    "siebert_roberta": {
        "hf_id": "siebert/sentiment-roberta-large-english",
        "display_name": "Siebert RoBERTa-Large (binary)",
        "license": "not_listed_in_cardData (see repo)",
        "max_tokens": 512,
        "three_class": False,  # Binary only — NEVER fabricate a neutral probability.
        "label_map": {"negative": "negative", "positive": "positive"},
        "fpb_overlap_risk": False,
    },
}

GEMINI_SENTIMENT_PROMPT_VERSION = "phase16-v1"
GEMINI_SENTIMENT_SYSTEM = (
    "You are a financial text sentiment classifier. Classify ONLY based on the supplied text. "
    "Do not invent facts, do not access external knowledge, and do not provide investment advice. "
    "Financial sentiment measures directional financial impact for the primary subject, NOT "
    "personal emotion. Routine factual/regulatory announcements with no clear directional impact "
    "must be classified as neutral. Return strict JSON only."
)


@dataclass(frozen=True)
class ModelPrediction:
    label: str
    probs: dict[str, float] | None
    latency_ms: float
    rationale: str | None = None
    subject: str | None = None
    evidence_phrase: str | None = None


def normalize_label(raw_label: str, label_map: dict[str, str]) -> str:
    key = raw_label.strip().lower()
    if key not in label_map:
        raise ValueError(f"Unmapped raw label '{raw_label}'. Known: {sorted(label_map.keys())}")
    return label_map[key]


class ExistingLexiconWrapper:
    """Model F — Current FinNews production lexicon classifier (untouched)."""

    key = "existing_lexicon"
    display_name = "Existing FinNews (lexicon-v1)"
    three_class = True
    license = "FinNews internal"

    def __init__(self) -> None:
        self._analyzer = LexiconFinancialSentimentAnalyzer()

    def predict_batch(self, texts: list[str], *, batch_size: int = 16) -> list[ModelPrediction]:
        _ = batch_size
        preds: list[ModelPrediction] = []
        for text in texts:
            t0 = time.perf_counter()
            out = self._analyzer.analyze(text or "")
            dt_ms = (time.perf_counter() - t0) * 1000.0
            preds.append(
                ModelPrediction(
                    label=out.sentiment_label,
                    probs={
                        "positive": out.positive_score,
                        "negative": out.negative_score,
                        "neutral": out.neutral_score,
                    },
                    latency_ms=round(dt_ms, 4),
                )
            )
        return preds


class GeminiSentimentWrapper:
    """Model E — Controlled structured-JSON Gemini baseline (cloud API only, no paid fallback)."""

    key = "gemini_cloud"
    display_name = "Gemini (gemini-3.5-flash-lite)"
    three_class = True
    license = "Google Gemini API free tier"

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "gemini-3.5-flash-lite",
        timeout_seconds: float = 30.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.api_key = api_key.strip()
        self.model = model
        self._client = client or httpx.Client(timeout=timeout_seconds)
        self._owns_client = client is None
        self.prompt_tokens = 0
        self.output_tokens = 0

    def parse_response_json(self, raw_text: str) -> tuple[str, str | None, str | None, str | None]:
        data = json.loads(raw_text)
        if not isinstance(data, dict):
            raise ValueError("Gemini output must be a JSON object.")
        label = str(data.get("sentiment", "")).strip().lower()
        if label not in CANONICAL_LABELS:
            raise ValueError(f"Invalid Gemini sentiment label: '{label}'")
        return (
            label,
            str(data.get("rationale")) if data.get("rationale") is not None else None,
            str(data.get("subject")) if data.get("subject") is not None else None,
            str(data.get("evidence_phrase")) if data.get("evidence_phrase") is not None else None,
        )

    def predict_one(self, text: str) -> ModelPrediction:
        if not self.api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured; cannot run Gemini baseline.")
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )
        payload = {
            "system_instruction": {"parts": [{"text": GEMINI_SENTIMENT_SYSTEM}]},
            "contents": [
                {
                    "parts": [
                        {
                            "text": (
                                f"Classify financial sentiment for:\n\n{text.strip()[:1500]}\n\n"
                                "Return JSON with keys: sentiment (positive|negative|neutral), "
                                "subject, evidence_phrase, rationale."
                            )
                        }
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.0,
                "maxOutputTokens": 200,
                "responseMimeType": "application/json",
            },
        }
        t0 = time.perf_counter()
        resp = self._client.post(url, params={"key": self.api_key}, json=payload)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        if resp.status_code == 429:
            raise RuntimeError("Gemini free-tier quota exceeded (HTTP 429). No paid fallback.")
        if resp.status_code >= 400:
            raise RuntimeError(f"Gemini API returned HTTP {resp.status_code}.")
        body = resp.json()
        usage = body.get("usageMetadata") or {}
        self.prompt_tokens += int(usage.get("promptTokenCount", 0))
        self.output_tokens += int(usage.get("candidatesTokenCount", 0))
        raw_text = body["candidates"][0]["content"]["parts"][0]["text"]
        label, rationale, subject, evidence = self.parse_response_json(raw_text)
        return ModelPrediction(
            label=label,
            probs=None,  # Gemini does not return calibrated class probabilities here.
            latency_ms=round(dt_ms, 2),
            rationale=rationale,
            subject=subject,
            evidence_phrase=evidence,
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()


class TransformersSentimentWrapper:
    """CPU/GPU Hugging Face classifier wrapper with exact config.json label normalization."""

    def __init__(self, spec_key: str, *, cache_dir: str | None = None) -> None:
        if spec_key not in HF_MODEL_SPECS:
            raise KeyError(f"Unknown model key '{spec_key}'")
        self.key = spec_key
        self.spec = HF_MODEL_SPECS[spec_key]
        self.hf_id: str = self.spec["hf_id"]
        self.display_name: str = self.spec["display_name"]
        self.three_class: bool = bool(self.spec["three_class"])
        self.label_map: dict[str, str] = self.spec["label_map"]
        self.max_tokens: int = int(self.spec["max_tokens"])

        import torch
        from transformers import (
            AutoModelForSequenceClassification,
            AutoTokenizer,
            BertForSequenceClassification,
            BertTokenizer,
        )

        self._torch = torch
        t0 = time.perf_counter()
        try:
            self.tokenizer = AutoTokenizer.from_pretrained(self.hf_id, cache_dir=cache_dir)
        except ValueError:
            # Older BERT repos (e.g. yiyanghkust/finbert-tone) ship vocab.txt without
            # tokenizer_config.json, which AutoTokenizer in transformers 5.x rejects.
            self.tokenizer = BertTokenizer.from_pretrained(self.hf_id, cache_dir=cache_dir)
        try:
            self.model = AutoModelForSequenceClassification.from_pretrained(
                self.hf_id, cache_dir=cache_dir
            )
        except ValueError:
            # Older BERT config.json files omit `model_type`.
            self.model = BertForSequenceClassification.from_pretrained(
                self.hf_id, cache_dir=cache_dir
            )
        self.model.eval()
        self.load_time_seconds = round(time.perf_counter() - t0, 3)
        self.id2label: dict[int, str] = {
            int(k): str(v) for k, v in self.model.config.id2label.items()
        }
        self.num_parameters = int(sum(p.numel() for p in self.model.parameters()))

    def predict_batch(self, texts: list[str], *, batch_size: int = 8) -> list[ModelPrediction]:
        preds: list[ModelPrediction] = []
        for start in range(0, len(texts), batch_size):
            batch = [
                t.strip() if t and t.strip() else " " for t in texts[start : start + batch_size]
            ]
            t0 = time.perf_counter()
            inputs = self.tokenizer(
                batch,
                padding=True,
                truncation=True,
                max_length=self.max_tokens,
                return_tensors="pt",
            )
            with self._torch.no_grad():
                logits = self.model(**inputs).logits
                probs_tensor = self._torch.softmax(logits, dim=-1).cpu().tolist()
            batch_ms = (time.perf_counter() - t0) * 1000.0
            per_item_ms = batch_ms / max(1, len(batch))
            for row_probs in probs_tensor:
                prob_dict: dict[str, float] = {}
                for idx, val in enumerate(row_probs):
                    canon = normalize_label(self.id2label[idx], self.label_map)
                    prob_dict[canon] = round(float(val), 6)
                best = max(prob_dict.items(), key=lambda kv: kv[1])[0]
                preds.append(
                    ModelPrediction(
                        label=best,
                        probs=prob_dict,
                        latency_ms=round(per_item_ms, 3),
                    )
                )
        return preds
