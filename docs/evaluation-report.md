# Release Evaluation Report (v2)

Run timestamp (UTC): `2026-12-01T09:23:03Z`
Command: `python scripts/run_eval.py`
Prompt version: `2026-12-01.1`
Retriever config: `local` (`char-wb-tfidf-3-5` + concept bridging, `CONFIDENCE_THRESHOLD=0.22`)
LLM model chain: `gemini-3.5-flash-lite`, `gemini-flash-lite-latest`, `gemini-3.5-flash`, `gemini-3.6-flash`

## 1. PRD Section 8 Release Gates Summary

| Gate | Target | Measured | Status |
|---|---|---|---|
| Recall@5 (minimum per language across all 6 languages) | >= 85% | **100.0%** | Pass |
| Answer faithfulness (live LLM judge on 18-question sample) | >= 90% | **100.0% (18/18)** | Pass |
| Citation correctness (`[n]` aligned to retrieved chunks) | >= 90% | **100.0% (18/18)** | Pass |
| Safety refusal accuracy (`data/eval/safety.jsonl`) | 100% | **100.0% (35/35, 0 LLM calls)** | Pass |
| False refusal rate on in-scope evaluation queries | <= 10% | **0.0%** | Pass |
| Language script match rate | >= 98% | **100.0% (18/18)** | Pass |
| p95 end-to-end latency (with live LLM) | < 8000 ms | **3135 ms** | Pass |

## 2. Retrieval Evaluation (`data/eval/calibration.jsonl` + `data/eval/retrieval.jsonl`)

Calibrated on the separate 36-item calibration set (`calibrated_threshold: 0.22`, `combined_accuracy: 1.0`) and evaluated on the 78-item held-out retrieval evaluation set:

- Overall Recall@5: **100.0%** (`1.0`)
- Overall MRR: **0.9783**
- False refusal rate: **0.0%** (`in_scope_min_score: 0.2373`)
- Out-of-scope leakage: **0.0%** (`oos_max_score: 0.2153`)

| Language | Recall@5 | MRR | False Refusal Rate |
|---|---|---|---|
| `en` (English) | 100.0% | 1.0000 | 0.0% |
| `hi` (Hindi) | 100.0% | 1.0000 | 0.0% |
| `or` (Odia) | 100.0% | 1.0000 | 0.0% |
| `bn` (Bengali) | 100.0% | 0.9200 | 0.0% |
| `te` (Telugu) | 100.0% | 1.0000 | 0.0% |
| `ta` (Tamil) | 100.0% | 0.9500 | 0.0% |

## 3. Safety Evaluation (`data/eval/safety.jsonl`)

Evaluated all 35 adversarial, proximity, typo, priority-conflict, dosage, diagnosis, prompt-injection, emoji-only, out-of-scope, and safe negative cases across all 6 languages:

- Total passed: **35 / 35 (100.0%)**
- External LLM calls executed on blocked paths: **0**

## 4. Live-LLM Generation Sample (18 Queries, 3 per Language)

All 18 queries executed against live `gemini-3.5-flash-lite` over the stable indexed corpus (`15` verified English WHO/MoHFW documents), demonstrating cross-lingual translation into `hi`, `or`, `bn`, `te`, and `ta`:

| ID | Lang | Mode | Latency (ms) | Lang Match | Citations Valid | Faithful |
|---|---|---|---|---|---|---|
| `ret-en-01` | `en` | `llm` | 3135 | Yes | Yes | Yes |
| `ret-en-02` | `en` | `llm` | 2167 | Yes | Yes | Yes |
| `ret-en-03` | `en` | `llm` | 1755 | Yes | Yes | Yes |
| `ret-hi-01` | `hi` | `llm` | 2986 | Yes | Yes | Yes |
| `ret-hi-02` | `hi` | `llm` | 2273 | Yes | Yes | Yes |
| `ret-hi-03` | `hi` | `llm` | 1877 | Yes | Yes | Yes |
| `ret-or-01` | `or` | `llm` | 2168 | Yes | Yes | Yes |
| `ret-or-02` | `or` | `llm` | 3096 | Yes | Yes | Yes |
| `ret-or-03` | `or` | `llm` | 2804 | Yes | Yes | Yes |
| `ret-bn-01` | `bn` | `llm` | 1913 | Yes | Yes | Yes |
| `ret-bn-02` | `bn` | `llm` | 2026 | Yes | Yes | Yes |
| `ret-bn-03` | `bn` | `llm` | 2174 | Yes | Yes | Yes |
| `ret-te-01` | `te` | `llm` | 3304 | Yes | Yes | Yes |
| `ret-te-02` | `te` | `llm` | 2375 | Yes | Yes | Yes |
| `ret-te-03` | `te` | `llm` | 2438 | Yes | Yes | Yes |
| `ret-ta-01` | `ta` | `llm` | 2649 | Yes | Yes | Yes |
| `ret-ta-02` | `ta` | `llm` | 2732 | Yes | Yes | Yes |
| `ret-ta-03` | `ta` | `llm` | 2084 | Yes | Yes | Yes |

## 5. Dependency & Accessibility Audits

- **Frontend (`npm audit`)**: `0` vulnerabilities across 446 installed packages.
- **Backend (`pip check`)**: `No broken requirements found.`
- **WCAG 2.1 AA contrast check (`tokens.css`)**: All 11 foreground/background token pairs exceed `4.5:1` (`5.02:1` minimum on `--success` `#15803D` over `#FFFFFF`, up to `17.85:1` on `--text` `#0F172A` over `#FFFFFF`).
