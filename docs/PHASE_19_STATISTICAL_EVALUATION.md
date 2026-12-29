# Phase 19 — Statistical Evaluation & Error Analysis

**Date:** 2026-12-29  
**Source Data:** Persisted Neon Run `7` (`bench-gha-52557693438`)  
**Methodology:** `2,000` stratified bootstrap resamples (`seed=42`), paired stratified bootstrap `Δ Macro F1`, exact two-sided binomial McNemar test, Holm-Bonferroni family-wise error correction (`m=10` pairs).

> [!NOTE]
> Pairwise comparisons below evaluate the **exact matched `n = 392 / 450` subset** (`dev=315`, `val=66`, `test=11`) completed by `gemini-3.5-flash-lite` prior to hitting the free-tier `500 RPD` cap. Final `n = 450` + full `test_69` statistics will update automatically after the remaining `58` test samples run post PT midnight reset.

---

## 1. All 10 Paired Comparisons (`n = 392` Matched Subset)

| Model A | Model B | `Δ Macro F1` (`95% CI`) | Sig @ 95% | `b` (A only) | `c` (B only) | Exact McNemar `p` | Holm-Bonferroni `p` |
| --- | --- | ---: | :---: | ---: | ---: | ---: | ---: |
| **`gemini-3.5-flash-lite`** | `prosus_finbert` | **`+0.1696`** (`[+0.1219, +0.2197]`) | **Yes** | **`85`** | `18` | `< 1e-6` | **`< 1e-6`** |
| **`gemini-3.5-flash-lite`** | `finbert_tone` | **`+0.2295`** (`[+0.1795, +0.2819]`) | **Yes** | **`114`** | `24` | `< 1e-6` | **`< 1e-6`** |
| **`gemini-3.5-flash-lite`** | `cardiff_roberta` | **`+0.2857`** (`[+0.2371, +0.3400]`) | **Yes** | **`136`** | `22` | `< 1e-6` | **`< 1e-6`** |
| **`gemini-3.5-flash-lite`** | `existing_lexicon` | **`+0.3599`** (`[+0.3050, +0.4177]`) | **Yes** | **`161`** | `25` | `< 1e-6` | **`< 1e-6`** |
| `prosus_finbert` | `finbert_tone` | `+0.0599` (`[+0.0054, +0.1112]`) | Yes (boot) | `68` | `45` | `0.0380` | `0.1141` |
| `prosus_finbert` | `cardiff_roberta` | `+0.1160` (`[+0.0621, +0.1704]`) | **Yes** | `92` | `45` | `7.3e-5` | `2.9e-4` |
| `prosus_finbert` | `existing_lexicon` | `+0.1902` (`[+0.1339, +0.2480]`) | **Yes** | `108` | `39` | `< 1e-6` | **`< 1e-6`** |
| `finbert_tone` | `cardiff_roberta` | `+0.0561` (`[-0.0004, +0.1146]`) | No | `81` | `57` | `0.0498` | `0.1141` |
| `finbert_tone` | `existing_lexicon` | `+0.1304` (`[+0.0784, +0.1866]`) | **Yes** | `77` | `31` | `1.1e-5` | `5.5e-5` |
| `cardiff_roberta` | `existing_lexicon` | `+0.0742` (`[+0.0143, +0.1336]`) | Yes (boot) | `74` | `52` | `0.0609` | `0.1141` |

**Interpretation:** Even on `n = 392`, **`gemini-3.5-flash-lite` beats every local 3-class model with completely non-overlapping 95% CIs and `p_holm < 1e-6`** (`85` Gemini-only wins vs `18` `ProsusAI/finbert`-only wins).

---

## 2. Gemini 3.5 Flash-Lite Error Analysis (`n = 392`, `49` Total Errors = `12.5%`)

| Error Category | Count | Interpretation |
| --- | ---: | --- |
| `neutral_as_positive` | `17` | Mostly factual positive product/macro news labelled `neutral` in TFNS |
| `positive_as_neutral` | `13` | Conservative abstention on mixed headlines & tiny index ticks (`+0.1%`) |
| `negative_as_neutral` | `8` | Small negative index ticks or factual technical support levels |
| `neutral_as_negative` | `8` | Risk/crisis/breach headlines carrying adverse framing |
| `positive_as_negative` | `2` | Counter-intuitive/reversal phrasing (`-73 vs -93`, bounce after `-55%`) |
| `negative_as_positive` | `1` | Rare polarity inversion |

### Representative Examples (`Gemini` Wins vs `ProsusAI/finbert`)
- `tfns-0001` (`positive` — `Gemini=positive`, `FinBERT=neutral`): *"This Is Why Peloton Stock Remains a Buy"*
- `tfns-0005` (`positive` — `Gemini=positive`, `FinBERT=neutral`): *"$BURL certainly isn't looking shabby"* (litotes)
- `tfns-0009` (`positive` — `Gemini=positive`, `FinBERT=neutral`): *"TechnipFMC started at buy with \$33 stock price target at Deutsche Bank"*
- `tfns-0016` (`positive` — `Gemini=positive`, `FinBERT=neutral`): *"Vanguard's explosive growth has 'taken on a life of its own'"*
- `tfns-0036` (`positive` — `Gemini=positive`, `FinBERT=neutral`): *"Here's what has stocks surging midday"*
- `tfns-0040` (`positive` — `Gemini=positive`, `FinBERT=neutral`): *"Industrials with nice bull flags breaking out today"*
- `fn-12` (`finnews17`, SEBI Defaulter Recovery Cert.): `Gemini=negative` (only 3-class model to detect enforcement/manipulation severity!).

### Representative Examples (`ProsusAI/finbert` Wins vs `Gemini`)
- `tfns-0031` (`positive` — `Gemini=neutral`, `FinBERT=positive`): *"$ANGO: beats by \$0.02, beats on revs; withdraws FY20 guidance"* (genuinely mixed headline)
- `tfns-0034` (`positive` — `Gemini=negative`, `FinBERT=positive`): *"Boeing 737 Max Net Orders Rise to -73 YTD in Nov. From -93 Oct. Yes, negative"* (fooled by literal `"Yes, negative"`)
- `tfns-0049` (`positive` — `Gemini=neutral`, `FinBERT=positive`): *"Organovo stockholders nix Tarveda merger; shares up 2% after hours"* (mixed corporate action)
- `tfns-0086` (`positive` — `Gemini=neutral`, `FinBERT=positive`): *"Dow up 26 points, or 0.1%; S&P 500 adds 1 point"* (tiny tick noise)
- `tfns-0154` (`negative` — `Gemini=neutral`, `FinBERT=negative`): *"Dow falls 0.5%; S&P 500 falls 0.3% at Friday's open"* (tiny tick noise)
