# Phase 19 — Final Model Selection Decision (COMPLETE)

**Date:** 2026-12-30  
**Status:** **FINAL — backed by complete `450/450` and `test_69` `69/69` cloud evaluation (Neon Run `8`)**  
**Production Changes Made:** **`NONE`** (no automatic model promotion; ready for separate approved rollout phase)

---

## 1. Formal Section 18 Conclusion

**Selected Option: `1. Gemini significantly outperforms FinBERT.`**

- **`gemini-3.5-flash-lite`** achieved **`0.8755` Macro F1 (`[0.8450, 0.9052]`)** on `full450` (`87.56%` Acc, `MCC 0.8134`) vs **`ProsusAI/finbert` `0.6924` (`[0.6499, 0.7332]`)** — **`Δ Macro F1 = +0.1831 [+0.1410, +0.2290]`**, **`101` Gemini-only wins vs `19` FinBERT-only wins** (`p_holm < 1e-6`).
- On the strict unseen held-out test split **`test_69`** (`23/23/23`), **`gemini-3.5-flash-lite`** achieved **`0.8990` Macro F1 (`[0.8254, 0.9570]`)** vs **`ProsusAI/finbert` `0.6157` (`[0.4985, 0.7337]`)** — **`+0.2833` Macro F1** (`62/69` correct, `7` errors).
- On the real **17-document FinNews corpus (`finnews17`, Run `4`)**, **`gemini-3.5-flash-lite`** was the **only** 3-class model to classify **SEBI's Market Manipulation Defaulter Recovery Certificate (`fn-12`)** as **`negative`** (alongside SEC `$68M` fraud `fn-2` as **`negative`** and `15/15` routine filings/central-bank releases as **`neutral`**).

---

## 2. Final Category Leaders (`full450`, Verified Cloud Data)

| Category | Winner | Verified Metric |
| --- | --- | --- |
| **Best 3-Class Macro F1** | **`gemini-3.5-flash-lite`** | **`0.8755`** (`test_69`: **`0.8990`**) · `0 MB` Render RAM · `₹0` |
| **Best Negative-Class Detector** | **`gemini-3.5-flash-lite`** | **`0.9231`** Neg F1 (`+0.1681` vs `ProsusAI/finbert 0.7550`) + caught SEBI `fn-12` & SEC `fn-2` |
| **Best Positive-Class Detector** | **`gemini-3.5-flash-lite`** | **`0.8779`** Pos F1 (`+0.2061` vs `finbert_tone 0.6718`) |
| **Best Neutral-Class Detector** | **`gemini-3.5-flash-lite`** | **`0.8255`** Neu F1 (`+0.1548` vs `ProsusAI/finbert 0.6707`) + `15/15` routine `finnews17` |
| **Fastest Inference** | `existing_lexicon` (`lexicon-v1`) | **`0.02 ms`**, `<1 MB` RAM, zero quota, `₹0` (`0.5163` Macro F1) |
| **Lowest Local RAM (ML)** | `ProsusAI/finbert` | `536.8 MB` RAM on GH Actions (still exceeds Render Free `512 MB`!) |
| **Binary-Only Reference (`n=300`, NOT 3-class)** | `siebert/sentiment-roberta-large-english` | `0.9567` binary Macro F1 (cannot output `neutral`) |

---

## 3. Recommended Production Architecture (For Separate Approved Rollout Phase)

**Recommended: Hybrid Two-Tier Cloud Architecture (`₹0`, Render-Safe `512 MB` RAM)**

1. **Primary classifier (inside GitHub Actions daily ingestion pipeline):** **`gemini-3.5-flash-lite`** (`temperature=0.0`, strict JSON `RESPONSE_SCHEMA`, `phase17-gemini-v1` prompt).
   - Daily ingestion volume (`~10–30` new public docs/day) uses only **`2–6%`** of the `~500 RPD` free-tier cap, preserving `94–98%` quota headroom for RAG/assistant queries.
   - Zero Render RAM cost (`0 MB`), returns `sentiment` + `evidence_phrase` + `rationale`, avoids `ProsusAI/finbert`'s `cc-by-nc-sa-4.0` non-commercial share-alike license restriction.
2. **Deterministic fallback (on HTTP `429`, API timeout, or high-volume burst):** Retain **`finnews-lexicon-v1`** (`0.02 ms`, `<1 MB` RAM, zero quota, Render-safe, `₹0`).
3. **Explicitly Rejected:**
   - `ProsusAI/finbert` on Render Free (exceeds `512 MB` RAM; `cc-by-nc-sa-4.0` non-commercial license; `-0.1831` Macro F1 behind Gemini).
   - `gemini-3.8-flash` & `gemini-4-hydrogen` for bulk sentiment (`~20 RPD` cap, `10.6–54.2 s` latency, `60%` reliability on `4-hydrogen`).
   - `siebert/sentiment-roberta-large-english` as a standalone 3-class classifier (no `neutral` class).

*(No production sentiment files or rows were changed during Phases 16–19.)*
