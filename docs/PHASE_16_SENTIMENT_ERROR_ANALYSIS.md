# Phase 16 — Financial Sentiment Error Analysis & Real Corpus Study

**Date:** 2026-12-29  
**Source Artifacts:** `backend/evaluation/sentiment/results.json`, `backend/evaluation/sentiment/error_analysis.json`, `backend/evaluation/sentiment/data/finnews_corpus_17.json`

---

## 1. Confusion Category Breakdown (`n=450`, MIT `twitter-financial-news-sentiment`)

| Error Type | `existing_lexicon` | `prosus_finbert` | `finbert_tone` | `cardiff_roberta` |
| --- | ---: | ---: | ---: | ---: |
| Positive → Neutral *(missed upside)* | **`91`** | `44` | `54` | `85` |
| Negative → Neutral *(missed risk)* | **`92`** | **`28`** | `67` | `71` |
| Neutral → Positive *(false bullish)* | `10` | `20` | `13` | `16` |
| Neutral → Negative *(false bearish)* | `5` | `18` | `7` | `8` |
| Positive → Negative *(severe polarity flip)* | `5` | **`20`** | `9` | `4` |
| Negative → Positive *(severe polarity flip)* | `7` | `8` | `9` | **`2`** |
| **Total errors / 450** | **`210`** (`46.7%`) | **`138`** (`30.7%`) | `159` (`35.3%`) | `186` (`41.3%`) |

### Key Error Patterns
1. **Severe neutral collapse in `existing_lexicon`:** Predicts `neutral` **`318/450` times (`70.7%`)**, missing `60.7%` of true positive and `61.3%` of true negative financial news because its ~107-word dictionary misses idioms, analyst ratings (`"buy"`, `"price target raised"`), and sales projections (`"doubling"`).
2. **`ProsusAI/finbert` recall strength vs. social-media shorthand:** Cuts missed negative risk news from `92` down to **`28`** (**`76.0%` negative recall!**). Its main weakness is **20 positive→negative flips** on informal Twitter/options jargon not common in Financial PhraseBank (e.g., `"calls bought to open"`).
3. **`yiyanghkust/finbert-tone` conservative on negative news:** Pretrained on corporate 10-K/10-Q/earnings-call tone, it catches `87` positives (`F1=0.6718`) but misses `67` negatives (including SEC's `$68M` fraud press release in the live FinNews corpus!).
4. **`CardiffNLP RoBERTa` blind to financial terminology:** General social-media sentiment treats factual analyst phrases (`"beats estimates"`, `"price target raised to $84 from $73"`) as `neutral` (`85` positive→neutral misses).

---

## 2. Representative Error Examples (Permitted Short Excerpts)

| Model | Sample | True → Pred | Excerpt | Root Cause |
| --- | --- | --- | --- | --- |
| `existing_lexicon` | `tfns-0001` | `pos → neu` | *"This Is Why Peloton Stock Remains a Buy"* | Missing financial rating term (`"buy"`) |
| `existing_lexicon` | `tfns-0008` | `pos → neu` | *"Qualcomm expects 5G phone sales to double in 2021"* | Missing `"double"` / growth phrasing |
| `existing_lexicon` | `tfns-0013` | `pos → neu` | *"Shares Three Years Ago Are Now Up 739%"* | Lexicon cannot parse `%` returns |
| `cardiff_roberta` | `tfns-0002` | `pos → neu` | *"Samsung first-quarter beats estimates; chips likely to prop up..."* | Non-financial pretraining misses earnings beat |
| `cardiff_roberta` | `tfns-0004` | `pos → neu` | *"State Street stock price target raised to $84 from $73"* | Domain gap (analyst revision = factual to general model) |
| `finbert_tone` | `tfns-0010` | `pos → neg` | *"Job growth swells in January"* | Tone mismatch (`"swells"` rare in 10-K filings) |
| `finbert_tone` | `tfns-0020` | `pos → neu` | *"STOCKS AT THE OPEN: Dow up 3.90%, Nasdaq up 2.68%"* | Numeric market move lacks prose keywords |
| `prosus_finbert` | `tfns-0009` | `pos → neu` | *"TechnipFMC started at buy with $33 stock price target"* | Short analyst rating initiation read as factual |
| `prosus_finbert` | `tfns-0022` | `pos → neg` | *"Tesla $TSLA with 1400 January 2022 $1280 calls bought to open"* | Options-trading slang absent from Financial PhraseBank |

---

## 3. Real FinNews Production Corpus Audit (`17` Official Documents)

> Note: These 17 live official documents are marked `requires_human_owner_review` and **excluded** from primary benchmark Macro F1.

| Doc | Source | Summary | `lexicon-v1` | `ProsusAI/finbert` | `finbert-tone` | `cardiff_roberta` | `siebert` *(binary)* |
| --- | --- | --- | :---: | :---: | :---: | :---: | :---: |
| `1` | Fed | Capital requirement maintained | `neutral` | `neutral` | `neutral` | `neutral` | `positive` |
| `2` | SEC PR | **Charges in $68M fraud scheme** | **`negative`** | **`negative`** | `neutral` *(miss!)* | **`negative`** | **`negative`** |
| `3` | ECB | Isabel Schnabel interview | `neutral` | `neutral` | `neutral` | `neutral` | `positive` |
| `4` | BoE | Standards Advisory Panel minutes | `neutral` | `neutral` | `neutral` | `neutral` | `positive` |
| `5–8, 11` | SEC EDGAR | Routine `10-K` / `8-K` filings | `neutral` | `neutral` | `neutral` | `neutral` | `pos` (`neg→pos` shift on #5) |
| `9` | Fed | Public comment on thresholds | `neutral` | `neutral` | `neutral` | `neutral` | `positive` |
| `10` | SEC PR | Rescinds Reg NMS Rules | `neutral` | `neutral` | `neutral` | `neutral` | `neg→pos` shift |
| **`12`** | **SEBI** | **Defaulter, Market Manipulation, Recovery Cert. 9301** | **`positive` *(BUG!)*** | **`neutral`** | **`neutral`** | **`neutral`** | **`negative`** |
| `13` | RBI | Public comments on NBFC directions | `neutral` | `neutral` | `neutral` | `neutral` | `positive` |
| `14` | RBI | Rural Co-op Digital Banking amendment | `neutral` | `neutral` | `neutral` | `neutral` | `positive` |
| `15` | RBI | Podcast on ULI | `neutral` | `neutral` | `neutral` | `neutral` | `positive` |
| `16` | BIS | ECB President confirmation | `neutral` | `neutral` | `neutral` | `neutral` | `positive` |
| `17` | BIS | Speech: Monetary policy & AI shocks | `neutral` | `neutral` | `neg→neu` shift | `neutral` | `positive` |

### Critical Finding: Why `lexicon-v1` Failed on SEBI `doc 12`
`POSITIVE_TERMS` contains `"recovery": 1.1` (intended for *economic/earnings recovery*), while `NEGATIVE_TERMS` lacks `"manipulation"`, `"defaulter"`, and `"remittance"`. Consequently, SEBI's **Market Manipulation Defaulter Recovery Certificate** was misclassified as **`positive`** (`conf=0.760`). **All three Transformer 3-class models eliminated that false positive immediately** (`neutral`), and binary `Siebert` flagged it `negative`.

---

## 4. Headline-Only vs. Headline + Excerpt Shift Analysis

| Model | Prediction Shifts (`headline` → `headline + excerpt`) | Affected Documents |
| --- | :---: | --- |
| `existing_lexicon` | `0 / 17` | None (most excerpts are metadata/short summaries) |
| `prosus_finbert` | `0 / 17` | None |
| `cardiff_roberta` | `0 / 17` | None |
| `finbert_tone` | `1 / 17` | `doc 17` (`negative` → `neutral` once symposium context added — **improved!**) |
| `siebert_roberta` | `2 / 17` | `doc 5` & `doc 10` (`negative` → `positive`) |

**Recommendation for FinNews input policy:** Continue passing `title + permitted_excerpt` (truncated cleanly at 512 tokens) because added context resolved `doc 17`'s false negative in `finbert-tone` without degrading `ProsusAI/finbert`.
