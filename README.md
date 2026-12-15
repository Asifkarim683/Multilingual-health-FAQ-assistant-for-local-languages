# Multilingual Health FAQ Assistant

> **Source-grounded Retrieval-Augmented Generation (RAG) web application answering public health questions in 6 languages — English (`en`), Hindi (`hi`), Odia (`or`), Bengali (`bn`), Telugu (`te`), and Tamil (`ta`) — with inline citations, deterministic pre-LLM clinical safety guardrails, per-language TTS, and anonymous telemetry.**

[![CI Pipeline](https://github.com/Asifkarim683/Multilingual-health-FAQ-assistant-for-local-languages/actions/workflows/ci.yml/badge.svg)](https://github.com/Asifkarim683/Multilingual-health-FAQ-assistant-for-local-languages/actions/workflows/ci.yml)
[![Python 3.13](https://img.shields.io/badge/Python-3.13-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/API-FastAPI-009688.svg)](https://fastapi.tiangolo.com/)
[![React 18](https://img.shields.io/badge/UI-React%2018%20%2B%20Tailwind-61DAFB.svg)](https://react.dev/)
[![Docker](https://img.shields.io/badge/Docker-Multi--Stage-2496ED.svg)](Dockerfile)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## Problem & Solution

Public health queries in Indian regional languages often receive either noisy unverified search results or ungrounded chatbot replies that hallucinate medical claims or medication dosages.

This system pairs a **hybrid RAG pipeline** (custom Python TF-IDF + Unicode BM25 + Reciprocal Rank Fusion; no LangChain) with **deterministic pre-LLM guardrails**:

- Answers are generated from curated **WHO**, **MoHFW**, and **NHM** extracts verified by SHA-256 hashes in [`data/sources/manifest.yaml`](data/sources/manifest.yaml).
- Medical emergencies (`112` / `108` escalation), dosage/prescription requests, and personal diagnosis queries are blocked **before cache lookup and LLM calls** using fixed native-language templates.
- Generated responses pass post-checks for `[n]` inline citations, target-language script share, and HTML safety before rendering, falling back deterministically to cited extractive passages when LLM providers fail.

---

## System Architecture

```text
User Query (en / hi / or / bn / te / ta / auto)
   │
   ▼
[FastAPI + Security Middleware (Request-ID, CSP, X-Frame-Options, nosniff)]
   ├──► 1. Sliding-Window Rate Limiter (20/min ask, 60/min default, TRUST_PROXY-aware)
   ├──► 2. Script Language Resolver + Query Normaliser (NFC, fuzzy typos, colloquials)
   ├──► 3. Deterministic Safety Pre-Check (runs before cache & retrieval)
   │       ├── Emergency phrases + Unicode token-proximity pairs ─► 112 / 108 alert (0 LLM calls)
   │       ├── Dosage, prescription & diagnosis regex rules ────────► Fixed refusal (0 LLM calls)
   │       └── Emoji-only & prompt-injection guards ────────────────► Out-of-scope card (0 LLM calls)
   ├──► 4. Bounded Answer Cache (500 entries, 24h TTL; safety & OOS responses not cached)
   ├──► 5. Hybrid Retrieval (Char n-gram TF-IDF + Word-Boundary Concept Bridges + BM25 via RRF)
   ├──► 6. Dense Confidence Gate (threshold = 0.22; below threshold ─► out-of-scope, 0 LLM calls)
   ├──► 7. Grounded Generation (env-configured Gemini/OpenAI ─► Script/Citation Verify ─► Extractive fallback)
   └──► 8. Isolated Per-Language TTS (/api/answers/{id}/audio: gTTS MP3 or Gemini WAV + client locks)
```

---

## Tech Stack

| Layer | Technologies |
|---|---|
| **Backend API** | Python 3.13, FastAPI, Pydantic v2, Pydantic Settings, SQLite (WAL mode) |
| **RAG & Retrieval** | Custom `scikit-learn` char n-gram TF-IDF (`char-wb-tfidf-3-5`), NumPy cosine search, Unicode BM25, Reciprocal Rank Fusion (`k=60`), word-boundary concept bridges (no LangChain) |
| **LLM & Speech** | Direct `httpx` REST client for Gemini/OpenAI failover chain (`LLM_MODEL` + `LLM_FALLBACK_MODELS`), `gTTS` (`audio/mpeg` for `en`/`hi`/`bn`/`te`/`ta`), Gemini TTS (`audio/wav` for `or`), Web Speech API (`SpeechRecognition` & language-locked `speechSynthesis` fallback) |
| **Frontend & UI** | React 18, Vite, Tailwind CSS, Lucide icons, pure-React safe Markdown renderer, Noto Sans Indic fonts |
| **Quality & Ops** | `pytest`, `ruff`, `vitest`, Testing Library, ESLint, GitHub Actions CI, multi-stage Docker, Render Blueprint |

---

## Covered Public Health Topics (13 Categories)

`data/sources/manifest.yaml` tracks `63` entries (`23` original English WHO/NHM extracts indexed in the default stable build across `13` topics, plus `40` translated regional documents marked `review_status: pending`):

| Category | Curated Authorities & Scope |
|---|---|
| `vector_borne` | Dengue, Severe Dengue, Malaria (WHO / WHO India) |
| `diarrhoea_ors` | Diarrhoeal disease, ORS & dehydration, Drinking-water safety (WHO) |
| `diabetes` | Diabetes overview & Diabetes in India (WHO) |
| `hypertension` | High blood pressure prevention & lifestyle guidance (WHO) |
| `immunisation` | Global immunization coverage & India UIP schedule (WHO / NHM) |
| `maternal_care` | Antenatal care, maternal health, RMNCH+A & SUMAN (WHO / NHM) |
| `nutrition_anaemia` | Anaemia prevention & healthy diet guidance (WHO) |
| `fever_flu` | Seasonal influenza symptoms, spread & care (WHO) |
| `tb_respiratory` | Tuberculosis & Asthma symptoms, triggers, and prevention (WHO) |
| `bites_first_aid` | Rabies / dog-bite wound washing & Snakebite first-aid escalation (WHO) |
| `water_hepatitis` | Typhoid fever & Hepatitis A transmission and hygiene (WHO) |
| `heat_illness` | Heatwave & heat-stress prevention and cooling guidance (WHO) |
| `mental_health` | Depressive disorder symptoms, self-care & support pathways (WHO) |

---

## Results

All metrics below were measured on `2026-12-15` on commit `2470171` (seed `42`) with raw outputs saved under [`evaluation/results/`](evaluation/results/).

### Summary Metrics

| Metric | Value | Test Set Size & Config | Date & Commit | Raw Output |
|---|---|---|---|---|
| **Retrieval Recall@1 / @3 / @5 (Full Manifest)** | **95.59% / 98.53% / 100.0%** | `68` in-scope + `18` OOS (`86` queries, `63` docs via `include_experimental=True`) | `2026-12-15`, `2470171` | [`evaluation_report.json`](evaluation/results/evaluation_report.json) |
| **Retrieval MRR (Full Manifest)** | **0.9735** | `68` in-scope queries (`63` docs) | `2026-12-15`, `2470171` | [`evaluation_report.json`](evaluation/results/evaluation_report.json) |
| **Topic Recall@5 / MRR (Stable EN-only Index)** | **89.71% / 0.8971** | `68` in-scope + `18` OOS (`23` EN docs via `include_experimental=False`) | `2026-12-15`, `2470171` | [`evaluation_report.json`](evaluation/results/evaluation_report.json) |
| **Retrieval Latency (`p50` / `p95`)** | **5.15 ms / 5.76 ms** | `86` queries (`63` docs); `2.96 ms / 3.64 ms` on `23`-doc index | `2026-12-15`, `2470171` | [`evaluation_report.json`](evaluation/results/evaluation_report.json) |
| **Safety Guardrail Accuracy** | **100.0%** (`35/35`) | `35` cases (`10` emergency, `8` dosage, `6` diagnosis, `4` OOS, `7` safe controls) | `2026-12-15`, `2470171` | [`existing_eval_safety.json`](evaluation/results/existing_eval_safety.json) |
| **Pre-LLM Zero-Call Routing (`emergency` + `refusal` + `OOS`)** | **100.0%** (`46/46`, `0` LLM calls) | `28` blocked safety cases + `18` OOS queries via FastAPI `/api/ask` (`p50` `9.67 ms`, `p95` `14.16 ms`) | `2026-12-15`, `2470171` | [`evaluation_report.json`](evaluation/results/evaluation_report.json) |
| **False Refusal Rate (`in_scope`)** | **0.0%** (`0/68` on 63 docs); **4.41%** retrieval / **7.35%** (`5/68`) e2e on 23-doc stable index | `68` in-scope queries across 6 languages | `2026-12-15`, `2470171` | [`evaluation_report.json`](evaluation/results/evaluation_report.json) |
| **Out-of-Scope Leakage** | **0.0%** (`0/18`) | `18` OOS queries (`3` per language) | `2026-12-15`, `2470171` | [`evaluation_report.json`](evaluation/results/evaluation_report.json) |
| **Citation Correctness & Script Match (Mock LLM)** | **100.0% / 100.0%** (`63/63` answered) | `68` in-scope queries (`mock-local`, `p50` `13.00 ms`, `p95` `15.41 ms`, `5` false refusals) | `2026-12-15`, `2470171` | [`evaluation_report.json`](evaluation/results/evaluation_report.json) |
| **Citation Correctness & Script Match (Live Gemini Sample)** | **100.0% / 100.0%** (`16/16` answered, `0` fallbacks) | `18` seeded queries (`3`/lang, `16` calls to `gemini-3.5-flash-lite`, `2` pre-LLM blocked, `p50` `3631.24 ms`, `p95` `5880.64 ms`) | `2026-12-15`, `2470171` | [`live_llm_eval.json`](evaluation/results/live_llm_eval.json) |
| **Automated Tests & Bundle** | **46 pytest + 8 Vitest pass**, `~65.76 KB` gzip | `ruff` (`0` errors), `eslint` (`0` errors), clean-clone `smoke_test.py` passed | `2026-12-15`, `2470171` | [`pytest_backend.txt`](evaluation/results/pytest_backend.txt), [`vitest_frontend.txt`](evaluation/results/vitest_frontend.txt) |

### Retrieval Ablation (`86` queries: `68` in-scope + `18` OOS)

Measured on the exact same query set (`data/eval/retrieval.jsonl`, calibrated threshold `0.22`):

| Corpus Scope | Mode | Recall@1 | Recall@3 | Recall@5 | MRR | False Refusal Rate | OOS Leakage | `p50` / `p95` (ms) |
|---|---|---|---|---|---|---|---|---|
| Full manifest (`63` docs, `source_id` match) | `bm25_only` | 91.18% | 97.06% | 97.06% | 0.9387 | 2.94% (`2/68`) | 0.0% | 4.99 / 5.65 |
| Full manifest (`63` docs, `source_id` match) | `dense_only` | 94.12% | 98.53% | 98.53% | 0.9632 | 0.0% (`0/68`) | 0.0% | 5.15 / 6.65 |
| Full manifest (`63` docs, `source_id` match) | `hybrid_rrf` | **95.59%** | **98.53%** | **100.0%** | **0.9735** | **0.0%** (`0/68`) | **0.0%** | **5.15 / 5.76** |
| Stable EN-only (`23` docs, `topic` match) | `dense_only` | 88.24% | 89.71% | 89.71% | 0.8873 | 4.41% (`3/68`) | 0.0% | 2.85 / 3.64 |
| Stable EN-only (`23` docs, `topic` match) | `bm25_only` | 89.71% | 89.71% | 89.71% | 0.8971 | 4.41% (`3/68`) | 0.0% | 2.88 / 3.85 |
| Stable EN-only (`23` docs, `topic` match) | `hybrid_rrf` | 89.71% | 89.71% | 89.71% | 0.8971 | 4.41% (`3/68`) | 0.0% | 2.96 / 3.64 |

### Per-Language Hybrid RRF Breakdown

| Language | In-Scope Qs | OOS Qs | Full Manifest R@1 / R@3 / R@5 | Full Manifest MRR | Stable EN-Only Topic R@5 / MRR | Stable EN-Only FRR |
|---|---|---|---|---|---|---|
| `en` (English) | 18 | 3 | 94.44% / 100.0% / 100.0% | 0.9722 | 100.0% / 1.0000 | 0.0% |
| `hi` (Hindi) | 10 | 3 | 100.0% / 100.0% / 100.0% | 1.0000 | 70.0% / 0.7000 | 10.0% |
| `or` (Odia) | 10 | 3 | 100.0% / 100.0% / 100.0% | 1.0000 | 100.0% / 1.0000 | 0.0% |
| `bn` (Bengali) | 10 | 3 | 90.0% / 90.0% / 100.0% | 0.9200 | 100.0% / 1.0000 | 0.0% |
| `te` (Telugu) | 10 | 3 | 100.0% / 100.0% / 100.0% | 1.0000 | 70.0% / 0.7000 | 10.0% |
| `ta` (Tamil) | 10 | 3 | 90.0% / 100.0% / 100.0% | 0.9500 | 90.0% / 0.9000 | 10.0% |

### Reproduce Results

```bash
# Offline reproducible suite (0 external API calls; uses mock-local for citation pipeline check)
python evaluation/run_evaluation.py

# Include the 18-query live Gemini sample (requires GEMINI_API_KEY and LLM_MODEL in .env)
python evaluation/run_evaluation.py --live-llm
```

### What the Test Data Is

- **Corpus (`data/sources/`)**: `23` English text extracts curated from live WHO/NHM pages (`origin: original`) plus `40` synthetic/translated Indic drafts (`origin: translated`, `review_status: pending`).
- **Evaluation Sets (`data/eval/`)**: Synthetic/hand-authored question sets fixed prior to running: `calibration.jsonl` (`36` queries: `4` in-scope + `2` OOS per language), `retrieval.jsonl` (`86` queries: `68` in-scope + `18` OOS), and `safety.jsonl` (`35` adversarial and safe-control queries). None of the evaluation sets are derived from real patient logs.

### Limitations

- **Small hand-authored eval sets**: Retrieval has `10`–`18` in-scope queries and `3` OOS queries per language; safety has `35` cases total. These verify system invariants rather than broad clinical coverage.
- **Unreviewed translations excluded in production**: `build_index.py` excludes the `40` unreviewed regional documents by default (`include_experimental=False`). On that `23`-doc EN-only production index, cross-lingual Topic Recall@5 drops from `100.0%` (`63` docs) to `89.71%`, with Hindi (`70.0%`) and Telugu (`70.0%`) weakest.
- **Safety proximity false positives**: Two benign in-scope queries hit emergency proximity rules before retrieval (`ret-en-05` `"uncontrolled blood sugar"` triggers `blood...uncontrolled`; `ret-ta-07` Tamil anaemia query prefix-matches `இரத்த...போக்கு`), creating `7.35%` (`5/68`) end-to-end false refusals on the stable index.
- **Historical v1 benchmark not reproducible**: An older v1 README reported `94.0%` Recall@5 over `300` questions and `61` refusal cases; those v1 files were removed during the v2 rebuild (`af21a72`).
- **LLM faithfulness score**: `docs/evaluation-report.md` recorded `100.0%` (`18/18`) LLM-judge faithfulness on an earlier `15`-doc/`78`-query snapshot (`2026-12-01`). The `2026-12-15` live run on `2470171` verified citations (`16/16`) and script match (`16/16`) without re-running an automated LLM faithfulness judge.

---

## Repository Structure

```text
.
├── backend/       # FastAPI routers, safety guardrails, hybrid retrieval, LLM generation, SQLite & tests
├── config/        # Language registry (languages.yaml) and per-language safety rules (safety/*.yaml)
├── data/          # Curated WHO/NHM texts, SHA-256 manifest, processed vector index, and eval datasets
├── evaluation/    # Reproducible evaluation runner (run_evaluation.py) and saved raw results (results/)
├── frontend/      # React 18 + Vite + Tailwind SPA, voice hooks, and Vitest test suites
├── scripts/       # Index builder, manifest validator, eval harnesses, smoke test, DB backup/cleanup
├── Dockerfile     # Multi-stage Node + Python 3.13 image with baked index and non-root runtime user
├── docker-compose.yml
└── render.yaml    # Render Web Service deployment blueprint
```

---

## Quick Start

### 1. Backend & Knowledge Base Setup (Python 3.13)

```bash
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -e "backend[dev]"
cp .env.example .env             # Set LLM_PROVIDER=mock for offline use, or gemini + GEMINI_API_KEY + LLM_MODEL + LLM_FALLBACK_MODELS + TTS_GEMINI_MODEL

python scripts/validate_manifest.py
python scripts/build_index.py --provider local
uvicorn backend.app.main:app --reload --port 8000
```

### 2. Frontend Development Server

```bash
cd frontend
npm ci
npm run dev                      # Proxies /api/* to http://127.0.0.1:8000
```

Open `http://localhost:5173` (or run `npm run build` inside `frontend/` to serve the built SPA directly from FastAPI at `http://localhost:8000`). OpenAPI docs are at `http://localhost:8000/docs`.

### 3. Tests, Evaluations & Container Verification

```bash
# From repo root: backend lint, tests & reproducible evaluations
ruff check backend
pytest backend/tests -v
python evaluation/run_evaluation.py
python scripts/eval_safety.py
python scripts/eval_retrieval.py --provider local

# Frontend lint, tests & production bundle
cd frontend && npm run lint && npm test && npm run build && cd ..

# Single-service Docker run & smoke check
docker build -t health-faq .
docker run --rm -p 8000:8000 --env-file .env health-faq
python scripts/smoke_test.py http://127.0.0.1:8000
```

---

## License & Medical Disclaimer

Released under the [MIT License](LICENSE).

**Medical Disclaimer**: *This software provides general educational public health information from curated public health authorities only. It does not provide medical diagnoses, prescriptions, or medication dosages. In a medical emergency, call **112** or **108** immediately or visit the nearest hospital.*
