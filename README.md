# Multilingual Health FAQ Assistant

> **Safety-first, source-grounded Retrieval-Augmented Generation (RAG) web application answering public health questions across 6 Indian languages — English (`en`), Hindi (`hi`), Odia (`or`), Bengali (`bn`), Telugu (`te`), and Tamil (`ta`) — with verifiable citations, deterministic clinical safety guardrails, multilingual TTS, and privacy-by-design telemetry.**

[![CI Pipeline](https://github.com/Asifkarim683/Multilingual-health-FAQ-assistant-for-local-languages/actions/workflows/ci.yml/badge.svg)](https://github.com/Asifkarim683/Multilingual-health-FAQ-assistant-for-local-languages/actions/workflows/ci.yml)
[![Python 3.13](https://img.shields.io/badge/Python-3.13-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/API-FastAPI-009688.svg)](https://fastapi.tiangolo.com/)
[![React 18](https://img.shields.io/badge/UI-React%2018%20%2B%20Tailwind-61DAFB.svg)](https://react.dev/)
[![Docker](https://img.shields.io/badge/Docker-Multi--Stage-2496ED.svg)](Dockerfile)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## Problem & Solution

Public health queries in regional Indian languages often suffer from two failure modes: keyword search mixes authoritative medical guidance with unverified blogs, while general-purpose chatbots hallucinate medical facts, invent citations, or offer unsafe dosage/diagnostic advice.

This system solves both problems using a **strictly grounded hybrid RAG architecture** paired with **deterministic pre-LLM safety guardrails**:

- Every answer is synthesized strictly from curated **WHO**, **MoHFW**, and **NHM** extracts validated by SHA-256 provenance manifests.
- Medical emergencies, medication dosage requests, and personal diagnosis queries are intercepted **before caching and LLM inference** using fixed, native-language templates.
- Every factual claim is checked post-generation to ensure valid inline citations (`[n]`), XSS safety, and script consistency with the target language.

---

## System Architecture

```text
User Query (en / hi / or / bn / te / ta / auto)
   │
   ▼
[FastAPI + Security Middleware (Request-ID, CSP, X-Frame-Options, nosniff)]
   ├──► 1. Sliding-Window Rate Limiter (20/min ask, 60/min default, TRUST_PROXY-aware)
   ├──► 2. Script Language Resolver + Query Normaliser (NFC, fuzzy medical typos, colloquials)
   ├──► 3. Deterministic Safety Pre-Check (ALWAYS executes before cache & retrieval)
   │       ├── Emergency phrases + Unicode token-proximity pairs ─► 112 / 108 alert (0 LLM calls)
   │       ├── Dosage, prescription & diagnosis regex rules ────────► Fixed refusal (0 LLM calls)
   │       └── Emoji-only & prompt-injection guards ────────────────► Out-of-scope card (0 LLM calls)
   ├──► 4. Bounded Answer Cache (500 entries, 24h TTL; safety & OOS responses never cached)
   ├──► 5. Hybrid Retrieval (Char n-gram TF-IDF + Word-Boundary Concept Bridges + BM25 via RRF)
   ├──► 6. Dense Confidence Gate (calibrated threshold = 0.22; below threshold ─► out-of-scope)
   ├──► 7. Grounded Generation (env-driven Gemini/OpenAI chain ─► Script/Citation Verify ─► Extractive fallback)
   └──► 8. Isolated Per-Language TTS (/api/answers/{id}/audio: gTTS MP3 or Gemini WAV + strict client locks)
```

---

## Tech Stack

| Layer | Technologies |
|---|---|
| **Backend API** | Python 3.13, FastAPI, Pydantic v2, Pydantic Settings, SQLite (WAL mode) |
| **RAG & Retrieval** | `scikit-learn` (char n-gram TF-IDF), NumPy cosine search, Unicode BM25, Reciprocal Rank Fusion (RRF), cross-lingual concept bridging |
| **LLM & Speech** | Ordered Gemini/OpenAI failover chain (`LLM_MODEL` + `LLM_FALLBACK_MODELS`), `gTTS` (`audio/mpeg` for `en`/`hi`/`bn`/`te`/`ta`), Gemini TTS (`audio/wav` for `or`), Web Speech API (`SpeechRecognition` & language-locked `speechSynthesis` fallback) |
| **Frontend & UI** | React 18, Vite, Tailwind CSS, Lucide icons, pure-React safe Markdown renderer, dynamic Noto Sans Indic fonts |
| **Quality & Ops** | `pytest`, `ruff`, `vitest`, Testing Library, ESLint, GitHub Actions CI, multi-stage Docker, Render Blueprint |

---

## Core Engineering Highlights

- **Pre-Cache Safety Invariant**: [`backend/app/safety/emergency.py`](backend/app/safety/emergency.py) evaluates exact phrases and bidirectional token-proximity windows across Latin and 5 Indic scripts before cache lookup or retrieval, eliminating any possibility of cached safety bypasses or LLM-generated emergency/dosage text.
- **Hybrid Cross-Lingual Retrieval**: Combines normalized character n-gram dense vectors (`3–5` char n-grams), multilingual BM25, and Reciprocal Rank Fusion (`k=60`) with word-boundary-guarded concept bridges (`CROSS_LINGUAL_CONCEPTS`) so Indic queries accurately retrieve English WHO/NHM passages without substring false positives.
- **Resilient Generation & Verification**: [`GroundedGenerator`](backend/app/generation/generator.py) prunes context to top chunks, enforces `[n]` citation validity and target-script share via [`verify.py`](backend/app/generation/verify.py), retries once on check failure, and degrades gracefully to a deterministic cited extractive summary ([`extractive.py`](backend/app/generation/extractive.py)) if upstream LLMs fail.
- **Language-Isolated Dual-Provider TTS**: Request-ID-scoped synthesis ([`speech/tts.py`](backend/app/speech/tts.py)) coalesces concurrent audio requests by cache key and verifies script alignment (`detect_script_language`). On the client, [`useAudio.js`](frontend/src/hooks/useAudio.js) uses monotonic sequence tokens, in-flight request locking, detached media event cleanup, and active-language switching resets so multiple voices never overlap or bleed across languages.
- **Provenance & Privacy by Design**:
  - Corpus integrity verified via LF-normalized SHA-256 hashes in [`data/sources/manifest.yaml`](data/sources/manifest.yaml) across `63` entries (`23` indexed English WHO/NHM documents spanning `13` public health topics + `40` regional translations awaiting native review).
  - SQLite [`query_logs`](backend/app/db/migrations/001_initial.sql) never stores raw question text, IP addresses, or free-text feedback, and supports 90-day retention cleanup.
- **Security Hardening**: Enforces `Content-Security-Policy`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, header-only API credentials, sliding-window rate limits, constant-time `X-Admin-Key` verification, and React-node-only Markdown rendering (zero `dangerouslySetInnerHTML`).

---

## Covered Public Health Topics (13 Categories)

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

## Verified Evaluation & Test Results

Measured via [`scripts/eval_retrieval.py`](scripts/eval_retrieval.py), [`scripts/eval_safety.py`](scripts/eval_safety.py), `pytest`, `vitest`, and [`scripts/run_eval.py`](scripts/run_eval.py):

| Metric | Target | Measured |
|---|---|---|
| **Retrieval Recall@5** (all 6 languages, 86 eval queries) | >= 85% per language | **100.0%** (`en`, `hi`, `or`, `bn`, `te`, `ta` = `100%`) |
| **Mean Reciprocal Rank (MRR)** | — | **0.9735** |
| **False Refusal / Out-of-Scope Leakage** | <= 10% false refusal | **0.0% false refusal / 0.0% leakage** (`min in-scope: 0.2211`, `max OOS: 0.2075`) |
| **Safety Guardrail Accuracy** (35 multi-script / adversarial cases) | 100% | **100.0%** (`35/35`, `0` LLM calls) |
| **Live-LLM Generation Sample** (`docs/evaluation-report.md`, 18 queries) | >= 90% faithful & cited | **100.0%** faithfulness, **100.0%** citations, **100.0%** script match, **3135 ms** p95 latency |
| **Automated Test Suites** | All pass | **46 backend `pytest`** (`ruff` clean) + **8 frontend `vitest`** (`eslint` clean) |
| **Frontend Production Bundle** | < 250 KB gzipped | **~65.8 KB** gzipped (HTML + CSS + JS) |

---

## Repository Structure

```text
.
├── backend/       # FastAPI routers, safety guardrails, hybrid retrieval, LLM generation, SQLite & tests
├── config/        # Language registry (languages.yaml) and per-language safety rules (safety/*.yaml)
├── data/          # Curated WHO/NHM texts, SHA-256 manifest, processed vector index, and eval datasets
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
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e "backend[dev]"
cp .env.example .env             # Set GEMINI_API_KEY, LLM_MODEL, LLM_FALLBACK_MODELS, TTS_GEMINI_MODEL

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

Open `http://localhost:5173` (or run `npm run build` inside `frontend/` to serve the bundled SPA directly from FastAPI at `http://localhost:8000`). OpenAPI docs are available at `http://localhost:8000/docs`.

### 3. Tests, Evaluations & Container Verification

```bash
# Backend lint, unit/integration/contract tests & evaluations
ruff check backend
pytest backend/tests -v
python scripts/eval_safety.py
python scripts/eval_retrieval.py --provider local
python scripts/run_eval.py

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
