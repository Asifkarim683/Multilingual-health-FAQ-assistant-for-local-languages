# Multilingual Health FAQ Assistant for Indian Local Languages (v2)

> **A safety-first, source-grounded Retrieval-Augmented Generation (RAG) assistant answering public health questions in English (`en`), Hindi (`hi`), Odia (`or`), Bengali (`bn`), Telugu (`te`), and Tamil (`ta`) with verifiable citations, deterministic safety guardrails, and privacy-by-design logging.**

[![Rebuild v2 CI](https://github.com/Asifkarim683/Multilingual-health-FAQ-assistant-for-local-languages/actions/workflows/rebuild-ci.yml/badge.svg)](https://github.com/Asifkarim683/Multilingual-health-FAQ-assistant-for-local-languages/actions/workflows/rebuild-ci.yml)
[![CI Pipeline (v1 Legacy)](https://github.com/Asifkarim683/Multilingual-health-FAQ-assistant-for-local-languages/actions/workflows/ci.yml/badge.svg)](https://github.com/Asifkarim683/Multilingual-health-FAQ-assistant-for-local-languages/actions/workflows/ci.yml)
[![Python 3.13](https://img.shields.io/badge/Python-3.13-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/API-FastAPI-009688.svg)](https://fastapi.tiangolo.com/)
[![React 18](https://img.shields.io/badge/UI-React%2018%20%2B%20Tailwind-61DAFB.svg)](https://react.dev/)
[![Docker](https://img.shields.io/badge/Docker-Multi--Stage-2496ED.svg)](health-faq-rebuild/Dockerfile)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> **Active Application Directory**: The rebuilt v2 production application lives in [`health-faq-rebuild/`](health-faq-rebuild/). The legacy v1 prototype remains at the repository root for historical reference (documented in [`docs/PROJECT_DOCUMENTATION.md`](docs/PROJECT_DOCUMENTATION.md)).

---

## Core Architecture (v2)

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
   ├──► 6. Dense Confidence Gate (calibrated threshold = 0.22 on separate calibration set)
   └──► 7. Grounded Generation (env-configured Gemini/OpenAI chain ─► Post-checks ─► 1 retry ─► Extractive fallback)
```

---

## Verified v2 Release Metrics

Measured with [`scripts/run_eval.py`](health-faq-rebuild/scripts/run_eval.py) and automated suites (full details in [`health-faq-rebuild/docs/evaluation-report.md`](health-faq-rebuild/docs/evaluation-report.md)):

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

## Key Engineering Highlights

- **Verified Provenance Corpus**: 55 source entries tracked in [`manifest.yaml`](health-faq-rebuild/data/sources/manifest.yaml) with authoritative WHO/MoHFW URLs, SHA-256 content hashes, `origin` tags, and strict `review_status` gating (the 15 verified English documents populate the stable index; unreviewed regional translations are flagged `experimental` in [`languages.yaml`](health-faq-rebuild/config/languages.yaml) until fluent native reviewers sign off).
- **Safety Before Cache & Proximity Matching**: [`emergency.py`](health-faq-rebuild/backend/app/safety/emergency.py) supports bidirectional token-window proximity pairs across Latin and Indic scripts (e.g., catching modifier-split phrases like `"मेरे सीने में बहुत तेज दर्द हो रहा है"`), routing immediately to `112` / `108` without hitting the LLM or cache.
- **No-Hardcoded-Model Fallback + Extractive Safety Net**: [`llm.py`](health-faq-rebuild/backend/app/generation/llm.py) reads primary and fallback model IDs from environment variables, automatically cascading across `404`/`429`/`5xx`/timeouts before falling back to cited extractive sentences ([`extractive.py`](health-faq-rebuild/backend/app/generation/extractive.py)).
- **XSS-Free Markdown & Dynamic Indic Typography**: [`markdown.js`](health-faq-rebuild/frontend/src/lib/markdown.js) parses a strict React AST without `dangerouslySetInnerHTML`, while [`languageFonts.js`](health-faq-rebuild/frontend/src/lib/languageFonts.js) loads Noto Sans script fonts dynamically per active language with `17px / 30px` Indic line height.
- **Voice & Language Capabilities**: Web Speech API input (`useSpeechRecognition`) with feature detection and graceful error states, paired with request-ID-scoped gTTS MP3 playback (`0.85x` / `1x` / `1.25x` + browser `speechSynthesis` fallback). Languages without a verified voice (such as Odia `or` in v1) automatically suppress the Listen control.
- **Privacy-by-Schema**: SQLite [`query_logs`](health-faq-rebuild/backend/app/db/migrations/001_initial.sql) intentionally stores zero raw question text, zero IP addresses, and zero user accounts, with 90-day retention cleanup ([`cleanup_logs.py`](health-faq-rebuild/scripts/cleanup_logs.py)).

---

## Quick Start (`health-faq-rebuild/`)

```bash
git clone https://github.com/Asifkarim683/Multilingual-health-FAQ-assistant-for-local-languages.git
cd Multilingual-health-FAQ-assistant-for-local-languages/health-faq-rebuild
```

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

Open `http://localhost:5173` (or `http://localhost:8000` after `npm run build` for single-service serving). Interactive OpenAPI docs live at `http://localhost:8000/docs`, matching [`docs/openapi.yaml`](health-faq-rebuild/docs/openapi.yaml).

### 3. Tests, Evaluations & Container Deployment

```bash
# Backend checks & evaluations
ruff check --config backend/pyproject.toml backend scripts
pytest backend/tests -v
python scripts/eval_safety.py
python scripts/eval_retrieval.py --provider local

# Frontend checks & production bundle
cd frontend && npm run lint && npm test && npm run build && cd ..

# Single-service container & operational scripts
docker build -t health-faq .
python scripts/smoke_test.py http://127.0.0.1:8000
python scripts/backup_db.py
python scripts/cleanup_logs.py
```

See [`health-faq-rebuild/README.md`](health-faq-rebuild/README.md) for the complete Render deployment, database restore, and rollback runbook.

---

## Documentation Index

- [`health-faq-rebuild/docs/PRD.md`](health-faq-rebuild/docs/PRD.md) — Product scope, v1 lessons, release gates
- [`health-faq-rebuild/docs/TRD.md`](health-faq-rebuild/docs/TRD.md) — System architecture, retrieval & generation design
- [`health-faq-rebuild/docs/schema.md`](health-faq-rebuild/docs/schema.md) — SQLite tables, manifest & config schemas
- [`health-faq-rebuild/docs/design.md`](health-faq-rebuild/docs/design.md) — UI tokens, typography, accessibility specs
- [`health-faq-rebuild/docs/APP_FLOW.md`](health-faq-rebuild/docs/APP_FLOW.md) — Screen states S1–S9 and edge-case flows
- [`health-faq-rebuild/docs/openapi.yaml`](health-faq-rebuild/docs/openapi.yaml) — Strict OpenAPI 3.1 API specification
- [`health-faq-rebuild/docs/testing.md`](health-faq-rebuild/docs/testing.md) — Automated, accessibility, and QA checklist
- [`health-faq-rebuild/docs/evaluation-report.md`](health-faq-rebuild/docs/evaluation-report.md) — Live Gemini & hybrid retrieval evaluation results
- [`health-faq-rebuild/docs/tracker.md`](health-faq-rebuild/docs/tracker.md) — Phase-by-phase progress & architecture decisions log

---

## License & Medical Disclaimer

Released under the [MIT License](LICENSE).

**Medical Disclaimer**: *This software provides general educational public health information from verified public health sources only. It does not provide medical diagnosis, clinical treatment plans, or medication dosages. In a medical emergency, contact **112** or **108** immediately or visit the nearest hospital.*
