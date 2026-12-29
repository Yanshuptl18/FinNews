# Phase 17 — Gemini Error Analysis Status

**Date:** 2026-12-29  
**Execution Status:** **`blocked_no_api_key`** (`0` live Gemini predictions collected; zero fabricated error analyses)

---

## 1. Current State

Because `GEMINI_API_KEY` is not configured in the local Windows environment, root `.env`, or `backend/.env`, **zero Gemini predictions** were generated for either:
- `backend/evaluation/sentiment/data/tfns_splits_450.json` (`450` labeled examples), or
- `backend/evaluation/sentiment/data/finnews_corpus_17.json` (`17` live FinNews official documents).

---

## 2. Targeted Diagnostic Cases Ready for Immediate Inspection Once Key Is Supplied

When `gemini_benchmark.py --stage full450` and `--stage finnews17` run, `gemini_checkpoint.json` records `sentiment`, `evidence_phrase`, and `rationale` for every sample. Priority error checks:

1. **SEBI Market Manipulation Defaulter Recovery Certificate (`doc 12`):**
   - `lexicon-v1`: **`positive` (confirmed bug due to `"recovery"`)**.
   - `ProsusAI/finbert`, `finbert-tone`, `cardiff_roberta`: `neutral`.
   - *Key question:* Does Gemini correctly classify this enforcement recovery certificate as `negative` (or `neutral`) rather than `positive`?
2. **SEC `$68M` Fraud Enforcement (`doc 2`):**
   - `lexicon-v1`, `ProsusAI/finbert`, `cardiff_roberta`: `negative`.
   - `finbert-tone`: `neutral` *(missed adverse enforcement)*.
   - *Key question:* Does Gemini catch the fraud enforcement as `negative`?
3. **Routine Regulatory & Central-Bank Releases (`docs 1, 5–11, 13–17`):**
   - All 3-class local models classified these `neutral`.
   - *Key question:* Does Gemini overclassify policy/regulatory notices as `negative`?
4. **Informal Options/Social-Media Jargon (`tfns-0022`, `tfns-0005`, `tfns-0006`):**
   - `ProsusAI/finbert` flipped `20` true positives to `negative` (e.g., `"calls bought to open"`).
   - *Key question:* Does Gemini's broader pretraining eliminate those polarity flips?

See [PHASE_16_SENTIMENT_ERROR_ANALYSIS.md](PHASE_16_SENTIMENT_ERROR_ANALYSIS.md) for the complete measured error breakdown across all local models.
