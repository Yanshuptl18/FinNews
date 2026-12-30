# Phase 19 — Final Statistical Evaluation & Error Analysis (`n = 450`)

**Date:** 2026-12-30  
**Source Data:** Persisted Neon Run **`8`** (`bench-gha-52713882850`, `2,700 / 2,700` complete, `0` duplicates)  
**Methodology:** `2,000` stratified bootstrap resamples (`seed=42`), paired stratified bootstrap `Δ Macro F1`, exact two-sided binomial McNemar test, Holm-Bonferroni family-wise error correction (`m=10` pairs).

---

## 1. All 10 Paired Comparisons (`full450`, Identical `n = 450` Sample IDs)

| Model A | Model B | `Δ Macro F1` (`95% CI`) | Sig @ 95% | `b` (A only) | `c` (B only) | Exact McNemar `p` | Holm-Bonferroni `p` |
| --- | --- | ---: | :---: | ---: | ---: | ---: | ---: |
| **`gemini-3.5-flash-lite`** | `prosus_finbert` | **`+0.1831`** (`[+0.1410, +0.2290]`) | **Yes** | **`101`** | `19` | `< 1e-6` | **`< 1e-6`** |
| **`gemini-3.5-flash-lite`** | `finbert_tone` | **`+0.2299`** (`[+0.1823, +0.2790]`) | **Yes** | **`129`** | `26` | `< 1e-6` | **`< 1e-6`** |
| **`gemini-3.5-flash-lite`** | `cardiff_roberta` | **`+0.2887`** (`[+0.2407, +0.3378]`) | **Yes** | **`154`** | `24` | `< 1e-6` | **`< 1e-6`** |
| **`gemini-3.5-flash-lite`** | `existing_lexicon` | **`+0.3591`** (`[+0.3066, +0.4119]`) | **Yes** | **`183`** | `29` | `< 1e-6` | **`< 1e-6`** |
| `prosus_finbert` | `cardiff_roberta` | `+0.1056` (`[+0.0541, +0.1621]`) | **Yes** | `103` | `55` | `1.66e-4` | `6.64e-4` |
| `prosus_finbert` | `existing_lexicon` | `+0.1760` (`[+0.1198, +0.2289]`) | **Yes** | `123` | `51` | `< 1e-6` | **`< 1e-6`** |
| `finbert_tone` | `existing_lexicon` | `+0.1293` (`[+0.0765, +0.1833]`) | **Yes** | `91` | `40` | `1.0e-5` | `5.0e-5` |
| `prosus_finbert` | `finbert_tone` | `+0.0468` (`[+0.0008, +0.0971]`) | Yes (boot) | `74` | `53` | `0.0755` | `0.1166` |
| `finbert_tone` | `cardiff_roberta` | `+0.0588` (`[+0.0016, +0.1162]`) | Yes (boot) | `93` | `66` | `0.0389` | `0.1166` |
| `cardiff_roberta` | `existing_lexicon` | `+0.0705` (`[+0.0135, +0.1256]`) | Yes (boot) | `85` | `61` | `0.0566` | `0.1166` |

*(Signs above normalized as `Model A − Model B` matching the Neon Run `8` `pairwise_stats` records.)*

**Key Statistical Finding:** **`gemini-3.5-flash-lite` beats every single 3-class model with zero 95% CI overlap and `p_holm < 1e-6`.** Against the strongest open-weight baseline (`ProsusAI/finbert`), Gemini won **`101` vs `19`** discordant samples (**5.3:1 win ratio**), lifting Macro F1 by **`+0.1831`** (`full450`) and **`+0.2833`** on the unseen held-out `test_69` split (`0.8990` vs `0.6157`).

---

## 2. Final Confusion Matrices (`full450`, Rows = True, Cols = Pred)

- **`gemini-3.5-flash-lite` (`56` errors / `450` = `12.4%`):**
  - `positive` (`150`): `133` pos, `2` neg, `15` neu
  - `negative` (`150`): `2` pos, `138` neg, `10` neu
  - `neutral` (`150`): `18` pos, `9` neg, `123` neu
- **`prosus_finbert` (`138` errors / `450` = `30.7%`):**
  - `positive` (`150`): `86` pos, `20` neg, `44` neu
  - `negative` (`150`): `8` pos, `114` neg, `28` neu
  - `neutral` (`150`): `20` pos, `18` neg, `112` neu
- **`gemini-3.5-flash-lite` on `test_69` (`7` errors / `69` = `10.1%`):**
  - `positive` (`23`): `21` pos, `0` neg, `2` neu
  - `negative` (`23`): `1` pos, `20` neg, `2` neu
  - `neutral` (`23`): `1` pos, `1` neg, `21` neu

---

## 3. Gemini 3.5 Flash-Lite Error Analysis (`full450`, `56` Total Errors)

| Error Category | `full450` Count | `test_69` Count | Pattern |
| --- | ---: | ---: | --- |
| `neutral_as_positive` | `18` | `1` | Factual product/macro announcements labelled `neutral` in TFNS |
| `positive_as_neutral` | `15` | `2` | Conservative abstention on mixed headlines & tiny index ticks (`+0.1%`) |
| `negative_as_neutral` | `10` | `2` | Small negative ticks or factual technical support levels |
| `neutral_as_negative` | `9` | `1` | Risk/crisis/breach headlines carrying adverse framing |
| `positive_as_negative` | `2` | `0` | Counter-intuitive/reversal phrasing (`-73 vs -93`, bounce after `-55%`) |
| `negative_as_positive` | `2` | `1` | Rare polarity inversion |

### Representative Disagreements (`Gemini` Wins vs `ProsusAI/finbert`)
- `tfns-0001` (`positive` — `Gemini=positive`, `FinBERT=neutral`): *"This Is Why Peloton Stock Remains a Buy"*
- `tfns-0005` (`positive` — `Gemini=positive`, `FinBERT=neutral`): *"$BURL certainly isn't looking shabby"* (litotes)
- `tfns-0009` (`positive` — `Gemini=positive`, `FinBERT=neutral`): *"TechnipFMC started at buy with \$33 stock price target at Deutsche Bank"*
- `tfns-0016` (`positive` — `Gemini=positive`, `FinBERT=neutral`): *"Vanguard's explosive growth has 'taken on a life of its own'"*
- `tfns-0036` (`positive` — `Gemini=positive`, `FinBERT=neutral`): *"Here's what has stocks surging midday"*
- `tfns-0040` (`positive` — `Gemini=positive`, `FinBERT=neutral`): *"Industrials with nice bull flags breaking out today"*
- `fn-12` (`finnews17`, SEBI Defaulter Recovery Cert.): `Gemini=negative` (only 3-class model to detect enforcement/manipulation severity!).

### Representative Disagreements (`ProsusAI/finbert` Wins vs `Gemini`)
- `tfns-0031` (`positive` — `Gemini=neutral`, `FinBERT=positive`): *"$ANGO: beats by \$0.02, beats on revs; withdraws FY20 guidance"* (mixed headline)
- `tfns-0034` (`positive` — `Gemini=negative`, `FinBERT=positive`): *"Boeing 737 Max Net Orders Rise to -73 YTD in Nov. From -93 Oct. Yes, negative"* (fooled by literal `"Yes, negative"`)
- `tfns-0049` (`positive` — `Gemini=neutral`, `FinBERT=positive`): *"Organovo stockholders nix Tarveda merger; shares up 2% after hours"* (mixed corporate action)
- `tfns-0086` (`positive` — `Gemini=neutral`, `FinBERT=positive`): *"Dow up 26 points, or 0.1%; S&P 500 adds 1 point"* (tiny tick noise)
- `tfns-0154` (`negative` — `Gemini=neutral`, `FinBERT=negative`): *"Dow falls 0.5%; S&P 500 falls 0.3% at Friday's open"* (tiny tick noise)
