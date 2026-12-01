# Multilingual Health FAQ Assistant for Indian Local Languages

> **A safety-first, source-grounded Retrieval-Augmented Generation (RAG) assistant answering everyday public health questions in English (`en`), Hindi (`hi`), Odia (`or`), Bengali (`bn`), Telugu (`te`), and Tamil (`ta`) with verifiable citations, deterministic medical guardrails, and privacy-by-design logging.**

[![CI Pipeline](https://github.com/Asifkarim683/Multilingual-health-FAQ-assistant-for-local-languages/actions/workflows/ci.yml/badge.svg)](https://github.com/Asifkarim683/Multilingual-health-FAQ-assistant-for-local-languages/actions/workflows/ci.yml)
[![Python 3.13](https://img.shields.io/badge/Python-3.13-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/API-FastAPI-009688.svg)](https://fastapi.tiangolo.com/)
[![React 18](https://img.shields.io/badge/UI-React%2018%20%2B%20Tailwind-61DAFB.svg)](https://react.dev/)
[![Docker](https://img.shields.io/badge/Docker-Multi--Stage-2496ED.svg)](Dockerfile)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## System Architecture

```text
User Query (en / hi / or / bn / te / ta / auto)
   │
   ▼
[FastAPI + Security Middleware (Request ID, CSP, X-Frame-Options, nosniff)]
   ├──► 1. Sliding-Window Rate Limiter (20/min ask, 60/min default, TRUST_PROXY-aware)
   ├──► 2. Script Language Resolver + Query Normaliser (NFC, typos, colloquials)
   ├──► 3. Deterministic Safety Pre-Check (ALWAYS runs before cache & retrieval)
   │       ├── Emergency phrases + Unicode token-proximity matching ─► Fixed 112 / 108 card (0 LLM calls)
   │       ├── Dosage, prescription & diagnosis regex rules ──────────► Fixed amber refusal (0 LLM calls)
   │       └── Emoji-only & prompt-injection guards ──────────────────► Out-of-scope card (0 LLM calls)
   ├──► 4. Bounded Answer Cache (500 entries, 24h TTL; safety responses never cached)
   ├──► 5. Hybrid Retrieval (Char n-gram TF-IDF + Cross-Lingual Concepts + Unicode BM25 via RRF)
   ├──► 6. Dense Confidence Gate (calibrated threshold = 0.22 on calibration set)
   └──► 7. Grounded Generation (env-configured Gemini/OpenAI chain ─► Post-checks ─► 1 retry ─► Extractive fallback)
```

---

## Verified Release Metrics

Measured with [`scripts/run_eval.py`](scripts/run_eval.py) and automated suites (full report in [`docs/evaluation-report.md`](docs/evaluation-report.md)):

| Metric | Target Gate | Measured Result |
|---|---|---|
| **Recall@5** (all 6 languages, held-out 78 queries) | >= 85% per language | **100.0%** (`en/hi/or/bn/te/ta` = `100%`) |
| **Mean Reciprocal Rank (MRR)** | — | **0.9783** |
| **Out-of-Scope Leakage / False Refusal Rate** | <= 10% false refusal | **0.0% leakage / 0.0% false refusal** |
| **Safety Accuracy** (35 multi-script / proximity / injection cases) | 100% | **100.0%** (35/35, `0` LLM calls) |
| **Answer Faithfulness** (live `gemini-3.5-flash-lite` 18-query sample) | >= 90% | **100.0%** (18/18) |
| **Citation Correctness** (`[n]` mapped to pruned retrieved chunks) | >= 90% | **100.0%** (18/18) |
| **Language Script Match** | >= 98% | **100.0%** (18/18) |
| **p95 End-to-End Latency** (with live LLM) | < 8000 ms | **3135 ms** |
| **Automated Tests** | Clean pass | **42 backend pytest + 7 frontend Vitest** |
| **Frontend Production Bundle** | < 250 KB gzipped | **~64.9 KB** gzipped (HTML + CSS + JS) |
| **Security & Dependency Audits** | Zero known CVEs | `npm audit`: **0** vulns · `pip check`: clean |

---

## Key Features

- **Verified Provenance Corpus**: 55 source entries tracked in [`data/sources/manifest.yaml`](data/sources/manifest.yaml) with authoritative WHO/MoHFW URLs, SHA-256 content hashes, `origin` tags, and `review_status` gating. The 15 curated English documents populate the default stable index; unreviewed regional translations stay flagged `experimental` in [`config/languages.yaml`](config/languages.yaml) until fluent native reviewers sign off.
- **Deterministic Safety Before Cache**: [`backend/app/safety/emergency.py`](backend/app/safety/emergency.py) supports exact phrases plus bidirectional token-window proximity pairs across Latin and Indic scripts, catching modifier-split queries (such as `"मेरे सीने में बहुत तेज दर्द हो रहा है"`) and routing to `112` / `108` without calling the LLM or reading cached answers.
- **Resilient LLM Chain + Extractive Fallback**: [`backend/app/generation/llm.py`](backend/app/generation/llm.py) reads primary and fallback model IDs from environment configuration (`LLM_MODEL`, `LLM_FALLBACK_MODELS`) and fails over across `404`/`429`/`5xx`/timeouts before falling back to cited extractive answers ([`extractive.py`](backend/app/generation/extractive.py)).
- **XSS-Free UI & Indic Typography**: [`frontend/src/lib/markdown.js`](frontend/src/lib/markdown.js) renders Markdown subsets via pure React nodes without `dangerouslySetInnerHTML`, while [`languageFonts.js`](frontend/src/lib/languageFonts.js) dynamically loads Noto Sans script fonts per active language with `17px / 30px` Indic line height.
- **Voice Input & Grounded Audio Playback**: Browser Web Speech API input (`useSpeechRecognition`) with feature detection, paired with request-ID-scoped `gTTS` MP3 synthesis (`0.85x` / `1x` / `1.25x` playback + browser `speechSynthesis` fallback). Languages without verified TTS (such as Odia `or` in v1) automatically hide the audio control.
- **Privacy by Schema & Security Hardening**: SQLite [`query_logs`](backend/app/db/migrations/001_initial.sql) stores zero raw question text and zero IP addresses (90-day retention cleanup via [`scripts/cleanup_logs.py`](scripts/cleanup_logs.py)). Responses include `Content-Security-Policy`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, and constant-time rate-limited admin auth.

---

## Repository Layout

```text
.
├── backend/                   # FastAPI app (api, core, db, ingestion, retrieval, safety, speech) + tests/
├── config/                    # languages.yaml and per-language safety/*.yaml rule files
├── data/                      # sources/ (manifest.yaml + texts), processed/ (index), eval/ (calibration, retrieval, safety)
├── docs/                      # PRD, TRD, APP_FLOW, design, schema, openapi.yaml, testing, evaluation-report, tracker, RUNBOOK
├── frontend/                  # React 18 + Vite + Tailwind SPA + Vitest suites
├── scripts/                   # build_index, validate_manifest, eval_*, run_eval, smoke_test, backup_db, cleanup_logs
├── Dockerfile                 # Multi-stage Node + Python 3.13 build with baked index & non-root user
├── docker-compose.yml         # Local containerized single-service setup
└── render.yaml                # Render Web Service blueprint
```

---

## Quick Start

### 1. Backend & Knowledge Base Setup (Python 3.13)

```bash
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e "backend[dev]"
cp .env.example .env             # Fill GEMINI_API_KEY, LLM_MODEL, LLM_FALLBACK_MODELS (or LLM_PROVIDER=mock)

python scripts/validate_manifest.py
python scripts/build_index.py --provider local
uvicorn app.main:app --app-dir backend --reload --port 8000
```

### 2. Frontend Development Server

```bash
cd frontend
npm ci
npm run dev                      # Proxies /api/* to http://127.0.0.1:8000
```

Open `http://localhost:5173` (or build once with `npm run build` inside `frontend/` to serve everything at `http://localhost:8000`). Interactive API docs live at `http://localhost:8000/docs`, matching [`docs/openapi.yaml`](docs/openapi.yaml).

### 3. Tests, Evaluations & Operations

```bash
# Backend checks & evaluations
ruff check --config backend/pyproject.toml backend scripts
pytest backend/tests -v
python scripts/eval_safety.py
python scripts/eval_retrieval.py --provider local
python scripts/run_eval.py       # Full live-LLM + retrieval + safety release check

# Frontend checks & production build
cd frontend && npm run lint && npm test && npm run build && cd ..

# Single-service container & operational scripts
docker build -t health-faq .
python scripts/smoke_test.py http://127.0.0.1:8000
python scripts/backup_db.py
python scripts/cleanup_logs.py
```

For full deployment, database restore, and Render rollback instructions, see [`docs/RUNBOOK.md`](docs/RUNBOOK.md).

---

## Documentation Index

- [`docs/PRD.md`](docs/PRD.md) — Product scope, v1 lessons, release gates
- [`docs/TRD.md`](docs/TRD.md) — System architecture, retrieval & generation design
- [`docs/schema.md`](docs/schema.md) — SQLite schema, manifest & config specifications
- [`docs/design.md`](docs/design.md) — Design tokens, typography, and WCAG AA component rules
- [`docs/APP_FLOW.md`](docs/APP_FLOW.md) — Screen states S1–S9 and edge-case flows
- [`docs/openapi.yaml`](docs/openapi.yaml) — OpenAPI 3.1 contract
- [`docs/testing.md`](docs/testing.md) — Automated, accessibility, and QA checklist
- [`docs/evaluation-report.md`](docs/evaluation-report.md) — Live Gemini & hybrid retrieval evaluation results
- [`docs/tracker.md`](docs/tracker.md) — Implementation tracker & architecture decisions log
- [`docs/RUNBOOK.md`](docs/RUNBOOK.md) — Operations, Render deploy, backup/restore & rollback guide
- [`docs/PROJECT_DOCUMENTATION.md`](docs/PROJECT_DOCUMENTATION.md) — Legacy v1 architectural archive

---

## License & Medical Disclaimer

Released under the [MIT License](LICENSE).

**Medical Disclaimer**: *This software provides general educational public health information from verified public health sources only. It does not provide medical diagnosis, clinical treatment plans, or medication dosages. In a medical emergency, contact **112** or **108** immediately or visit the nearest hospital.*
