# Phase 19 — Final Model Selection Decision (Interim pending 58 `test_69` Samples)

**Date:** 2026-12-29  
**Production Changes Made:** **`NONE`** (no automatic model promotion)

---

## 1. Formal Section 18 Conclusion

**Selected Option: `5. Insufficient completed data or quota`** *(strictly adhering to Phase 19 Acceptance Criteria #1 & #2, because `gemini-3.5-flash-lite` completed `392 / 450` before hitting the `500 RPD` free-tier daily quota; `58` `test_69` samples remain for post-reset completion.)*

**Strong Interim Evidence (`n = 392` exact matched pairs, `dev=315`, `val=66`, `test=11`):**
- On the completed `392`-sample matched subset, **`gemini-3.5-flash-lite` significantly outperforms `ProsusAI/finbert` and every other 3-class candidate** (`0.8744 [0.8409, 0.9052]` vs `0.7048 [0.6572, 0.7479]`, **`Δ Macro F1 = +0.1696`**, `85` Gemini-only wins vs `18` FinBERT-only wins, **`p_holm < 1e-6`**).
- Once the final **`58` `test_69` samples** complete after `2026-12-30T08:00Z` (`13:30 IST`), update this report to formalize Option **1 (`Gemini significantly outperforms FinBERT`)** if confirmed on full `n = 450` and `test_69`.

---

## 2. Category Leaders (Grounded in Verified Cloud Data)

| Category | Winner | Evidence |
| --- | --- | --- |
| Best 3-Class (Full `450/450` Completed) | `ProsusAI/finbert` | `0.6924` Macro F1 (`cc-by-nc-sa-4.0`, **`858 MB`–`531 MB` RAM** — cannot run on Render Free `512 MB`) |
| Best 3-Class (Matched `n=392` Interim) | **`gemini-3.5-flash-lite`** | **`0.8744`** Macro F1 (`+0.1696` vs `ProsusAI/finbert`, `p_holm < 1e-6`, `0 MB` Render RAM, `₹0`) |
| Best Negative-Class Detector (`n=392`) | **`gemini-3.5-flash-lite`** | **`0.9255`** Neg F1 + caught SEBI `fn-12` defaulter recovery cert. & SEC `fn-2` fraud |
| Best Positive-Class Detector (`n=392`) | **`gemini-3.5-flash-lite`** | **`0.8817`** Pos F1 |
| Best Neutral-Class Detector (`n=392`) | **`gemini-3.5-flash-lite`** | **`0.8160`** Neu F1 (`15/15` routine filings/central bank releases on `finnews17`) |
| Fastest / Lowest Memory | `existing_lexicon` (`lexicon-v1`) | **`0.02 ms`**, `<1 MB` RAM, zero quota, `₹0`, Render-safe (lowest accuracy: `0.5163` Macro F1) |
| Binary-Only Reference (`n=300`, NOT 3-class) | `siebert/sentiment-roberta-large-english` | `0.9567` binary Macro F1 (cannot output `neutral` — unsuitable as standalone 3-class FinNews classifier) |

---

## 3. Recommended Production Architecture (For Future Approval — Zero Changes Yet)

**Recommended: Hybrid Two-Tier Cloud Architecture (`₹0`, Render-Safe `512 MB` RAM)**
1. **Primary (high-value / newly ingested documents in GitHub Actions daily pipeline):** **`gemini-3.5-flash-lite`** via standard free-tier API (`~10–30` new docs/day fits easily inside `500 RPD` with `~95%` quota headroom left for RAG/assistant!), returning `sentiment` + `evidence_phrase` + `rationale` with **0 MB** Render RAM.
2. **Fallback (when Gemini `429` quota is exhausted, API unreachable, or during high-volume bursts):** Retain existing **`finnews-lexicon-v1`** (`0.02 ms`, `<1 MB` RAM, Render-safe, zero cost, zero non-commercial share-alike license restriction unlike `ProsusAI/finbert`'s `cc-by-nc-sa-4.0`).
3. **Do NOT deploy `ProsusAI/finbert` on Render Free** (exceeds `512 MB` RAM and carries `cc-by-nc-sa-4.0` non-commercial license).
4. **Do NOT deploy `gemini-3.8-flash` or `gemini-4-hydrogen` for bulk sentiment** (`~20 RPD` cap, `10.6–54.2 s` latency, `60%` reliability on `4-hydrogen`).

*(No production sentiment code or rows have been modified. Switching production sentiment to this hybrid architecture should be done in a separate approved phase after completing the final `58` `test_69` samples.)*
