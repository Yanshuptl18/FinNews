# Phase 17 — Gemini Cost, Pricing & Quota Report

**Date:** 2026-12-29  
**Actual Gemini API Cost Incurred:** **`₹0`** (**`0` API calls executed**)  
**Paid Billing Enabled / Fallback:** **`False`** (`billing_enabled: false`, `paid_fallback_enabled: false`)

---

## 1. Environment Key Audit (Values Never Printed)

| Location Checked | `GEMINI_API_KEY` Present? |
| --- | :---: |
| Process environment (`$env:GEMINI_API_KEY`) | `False` |
| Root `E:\project\FinNews\.env` | `False` |
| Backend `E:\project\FinNews\backend\.env` | `False` |

*(No attempt was made to retrieve secret values from Render or GitHub Actions.)*

---

## 2. Official Gemini Free-Tier Pricing & Rate-Limit Findings (`2026-12-29`)

Verified via `ai.google.dev` documentation (`models`, `pricing`, `rate-limits`). **Free-tier limits are enforced per Google AI Studio project and can change; verify live quotas at `https://aistudio.google.com/rate-limit` before running Stage C.**

| Model ID | Free-Tier Input/Output | Paid Rates (Reference — NOT Used) | Reported Free-Tier Quotas | Days Needed for `450` Examples |
| --- | --- | --- | --- | :---: |
| `gemini-3.5-flash-lite` | **`$0` / free** *(caching paid-only)* | `$0.30 / $2.50` per 1M tokens | ~`15 RPM`, ~`500 RPD`, ~`250K TPM` | **`1` day** *(~35 min at `4.5 s` pacing)* |
| `gemini-3.8-flash` | **`$0` / free** | Paid standard tier | ~`5 RPM`, ~`20 RPD`, ~`250K TPM` | ~`23` days *(or evaluate pilot30/subset)* |
| `gemini-4-hydrogen` | **`$0` / free** *(implicit cache free)* | `$1.50 / $7.50` per 1M tokens | ~`5 RPM`, ~`20 RPD`, ~`250K TPM` | ~`23` days *(or evaluate pilot30/subset)* |

### Data Privacy Condition (Free Tier)
Per Google AI Studio terms, prompts and outputs sent via the **Free Tier** may be used by Google to improve its products and services. Only **publicly permitted news excerpts** (`zeroshot/twitter-financial-news-sentiment` MIT + public RSS/SEC metadata) should be submitted.

---

## 3. Pre-Run Token & Request Budget Estimates *(Labelled Estimates — Not Measured)*

- System instruction + prompt wrapper ≈ `~190` tokens/request.
- Average TFNS financial tweet/headline ≈ `~35` tokens/request.
- Structured JSON response (`sentiment`, `evidence_phrase`, `rationale`) ≈ `~55` tokens/request.
- **Estimated per model (`450` requests):** ~`101K` input tokens + ~`25K` output tokens = ~`126K` total tokens (`450` requests).
- **Stage A (`smoke10` × 3 models):** `30` requests (~`8.4K` est. tokens).
- **Stage B (`pilot30` × `gemini-3.5-flash-lite`):** `30` requests (~`8.4K` est. tokens).
- **Stage C (`full450` + `finnews17` on `gemini-3.5-flash-lite`):** `467` requests (fits within `500 RPD` reported allowance in 1 day with zero cost!).

---

## 4. Safety Guarantees in `gemini_benchmark.py`

- Auth strictly via `x-goog-api-key` HTTP header (never query strings or logs).
- `billing_required`, `403`, `404`, and `daily_quota_exhausted` trigger an immediate hard stop preserving `gemini_checkpoint.json`.
- Zero automatic fallback to paid tiers or alternative paid providers.
- Key redaction built into `_sanitize_error()`.
