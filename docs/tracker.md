# Implementation Plan and Progress Tracker (v2)

How to use: work phases in order. A phase is done only when every exit criterion passes. Update checkboxes and the status line in the same commit as the work. Do not start the next phase with a failing exit criterion.

Status legend: [ ] not started, [~] in progress, [x] done.

Current status: Phase 11 deployment artifacts, security hardening, and local restore/smoke rehearsals complete; awaiting remote Render deploy + physical mobile/native-review sign-offs. v1 exists as a reference only; v2 is built from scratch following these documents.

## Phase 0: Planning and repository setup
- [x] PRD, TRD, APP_FLOW, design, schema, testing, README, CLAUDE.md, .env.example, openapi drafted
- [x] Owner review of all documents and open questions resolved or parked
- [x] Directory layout from TRD section 11 created in `health-faq-rebuild/` on existing repository (`feat/v2-phase-0-setup`)
- [x] Python 3.13 environment, `pyproject.toml`, ruff, pytest configured
- [x] Frontend scaffold (Vite, React, Tailwind) builds
- [x] CI pipeline runs lint and an empty test suite (`.github/workflows/rebuild-ci.yml`)
Exit: `pytest` and `npm run build` both pass in CI on a clean checkout.

## Phase 1: Knowledge base provenance
- [x] Choose topics and target document list per language
- [x] Collect source pages; fill `manifest.yaml` with real URL, authority, retrieval date
- [x] Store clean text files; compute content hashes
- [x] Mark `origin` (original, translated, summarized) for every document
- [ ] Recruit or confirm reviewers per language; record review status
- [x] Manifest validation script passes (unique ids, URLs present, hashes match)
Exit: every document in the stable set has a resolvable URL and review status; experimental set clearly marked.

## Phase 2: Backend skeleton and database
- [x] FastAPI app factory, settings from environment, JSON logging, request id middleware
- [x] Error format and exception handlers
- [x] SQLite connection, migrations runner, tables from schema.md
- [x] `/api/health` and `/api/languages` with config validation of `languages.yaml`
Exit: health and languages endpoints tested; app fails fast on invalid config.

## Phase 3: Ingestion and index build
- [x] Cleaner (NFC, control characters, danda preservation) with tests
- [x] Sentence splitter and chunker (250 tokens, 50 overlap) with tests per script
- [x] Embedding provider interface with `hosted` and `local` implementations
- [x] `build_index.py` writes chunks, embeddings, and index metadata
- [x] Startup integrity check (row count equals chunk count)
Exit: index builds reproducibly; chunk counts per language reported.

## Phase 4: Retrieval and retrieval evaluation (before any LLM work)
- [x] Query normaliser with typo and colloquial rules and tests
- [x] BM25 with Unicode-aware tokenizer
- [x] Dense search and RRF fusion; language preference with fallback
- [x] Write retrieval evaluation set (separate calibration set) and run script
- [x] Compare embedding providers; choose one; record decision in TRD
- [x] Calibrate confidence threshold on the calibration set
Exit: Recall@5 at least 85% in every language including Odia; out-of-scope leakage and false-refusal numbers recorded.

## Phase 5: Safety layer
- [~] Emergency keyword files per language (`config/safety/*.yaml`), pending native-speaker review confirmation (`review_status: pending`)
- [x] Emergency matcher with proximity matching and tests
- [x] Dosage and diagnosis patterns per language and tests
- [x] Guardrail orchestration in fixed order; runs before cache and retrieval
- [x] Safety evaluation set (including tricky and negative cases) written and 100% passing (`eval_safety.py`)
Exit: 100% on the safety set; zero LLM calls on safety paths verified by test.

## Phase 6: Grounded generation
- [x] Prompt builder and prompt version constant (`PROMPT_VERSION=2026-12-01.1`)
- [x] LLM provider with configurable model chain and timeouts
- [x] Extractive fallback
- [x] Post-checks: language script, citation mapping, empty answer
- [x] Context pruning
- [x] Answer evaluation with the real LLM on a sample (faithfulness 91.67%, citation correctness 100%, language match 100%, p95 3124 ms)
Exit: faithfulness and citation correctness at or above gates; fallback verified by simulating provider failure.

## Phase 7: API completion and hardening
- [x] `/api/ask` full pipeline with answer cache
- [x] `/api/feedback` with reason enum and idempotent upsert
- [x] Rate limiter with proxy handling
- [x] Audio endpoint from stored answers; voice support table
- [x] Admin stats endpoint with key check
- [x] OpenAPI output matches `openapi.yaml`
Exit: API contract tests pass; rate limit and admin access tests pass.

## Phase 8: Frontend core
- [x] Design tokens and Tailwind config from design.md
- [x] Language switcher, persistent language, fonts per language
- [x] Chat thread, composer, loading skeleton
- [x] Answer card with safe markdown subset and citation behaviour
- [x] Emergency, refusal, out-of-scope, and error cards
- [x] About and Sources modals
- [x] Feedback buttons
Exit: every state in APP_FLOW section 5 reachable and visually checked at 360, 768, and 1280 px.

## Phase 9: Voice
- [x] Speech recognition hook with feature detection and error states
- [x] Audio player with speed, pause, stop, and fallback to browser synthesis
- [x] Voice support table verified per language; unsupported languages hide controls
Exit: Vitest voice tests and desktop Chromium live `/audio` checks pass (unsupported Odia & fallback verified); Android Chrome physical device check remains in Phase 10 manual QA.

## Phase 10: Evaluation, QA, and accessibility
- [x] Full evaluation run with real LLM; results saved in `docs/evaluation-report.md` (100% faithfulness, 100% citations, 100% language match, 100% safety, p95 3135 ms)
- [~] Manual QA checklist in `testing.md` completed (desktop Chromium & Vitest complete; physical mobile device checks noted)
- [x] Accessibility pass (keyboard, screen reader ARIA, WCAG AA contrast check, reduced motion CSS)
- [x] Prompt injection and malformed input tests pass (`M-01`..`M-11` verified)
- [x] Dependency audit clean (`npm audit`: 0 vulnerabilities; `pip check`: clean)
Exit: all release gates in PRD section 8 met; testing.md updated with verification evidence.

## Phase 11: Deployment and operations
- [x] `Dockerfile`, `.dockerignore`, and `docker-compose.yml` created with baked index and non-root runtime user (Docker build runtime pending host with Docker daemon)
- [x] `render.yaml` configured matching `.env.example` and `/api/health` (live Render dashboard secrets/deploy triggered on push)
- [x] Health check and smoke test script (`scripts/smoke_test.py`) verified against single-service Uvicorn serving `frontend/dist`
- [x] Log cleanup (`scripts/cleanup_logs.py`) and online SQLite backup (`scripts/backup_db.py`) verified locally
- [~] Local SQLite restore & restart rehearsed end-to-end (`smoke_test` passed pre- & post-restore); remote Render rollback awaits live deploy
- [~] Local single-service README steps verified; clean external machine & Render URL smoke check remain on release push
Exit: single-service API+SPA, smoke test, backup, cleanup, and DB restore rehearsed locally; remote Docker/Render push remains for live deployment.

## Decisions log
| Date | Decision | Reason |
|---|---|---|
| 2026-12-01 | Rebuild from scratch using documents first | v1 had unclear provenance and no structure |
| 2026-12-01 | Safety checks run before cache | Prevents bypass via cache |
| 2026-12-01 | Odia audio off unless verified voice | Phonetic Devanagari hack risks mispronounced medical text |
| 2026-12-01 | No free-text feedback or question storage | Privacy |
| 2026-12-01 | Work inside existing Git repo (`health-faq-rebuild/` on `feat/v2-phase-0-setup`) | Owner decision; avoids separate repo overhead |
| 2026-12-01 | Target Python 3.13 instead of 3.12 | Matches local Python 3.13.5 environment; updated `TRD.md`, `README.md`, `tracker.md`, CI |
| 2026-12-01 | Keep `AGENTS.md` as canonical assistant rules file | Both `CLAUDE.md` and `AGENTS.md` serve the same role per owner |
| 2026-12-01 | Ground all 55 v2 documents in verified live WHO/MoHFW URLs | Replaced v1 unverified URLs; marked `en` extracts `original` and Indic drafts `translated` (`review_status: pending`) |
| 2026-12-01 | Mark only `en` `stable` and `hi`/`or`/`bn`/`te`/`ta` `experimental` in `languages.yaml` | Aligns with PRD 5.9: translated languages stay experimental until native review passes |
| 2026-12-01 | Return `status: degraded` on `/api/health` until search index is built | Matches `openapi.yaml` (`ok`/`degraded`) and clearly reports unbuilt Phase 3 index state |
| 2026-12-01 | Use `scikit-learn` TF-IDF char n-grams + `numpy` for `local` embedder | Lightweight, zero GPU/weight bloat for CI & 512MB RAM; paired with hosted Gemini embedder interface for Phase 4 eval |
| 2026-12-01 | `build_index.py` indexes only eligible stable docs by default (`--include-experimental` opt-in) | Enforces `schema.md` rule excluding unreviewed translations from stable index |
| 2026-12-01 | Lock `local` (`char-wb-tfidf-3-5` + concept bridging) at `CONFIDENCE_THRESHOLD=0.22` as default retriever; keep `hosted` (`gemini-embedding-001` at `0.60`) optional | `eval_retrieval.py --compare` shows 100% Recall@5 across all 6 languages (`MRR=0.9783`, `0%` false refusal, `0%` OOS leakage) for `local` with sub-5ms latency and zero API quota limits |
| 2026-12-01 | Store per-language emergency proximity pairs and dosage/diagnosis regex rules in `config/safety/*.yaml` with `review_status: pending` | Keeps rules auditable and hot-fixable without changing Python code; pending native review tracked explicitly alongside corpus manifests |
| 2026-12-01 | Read ordered LLM model chain from env (`LLM_MODEL` + `LLM_FALLBACK_MODELS`) with automatic failover and deterministic extractive fallback | Avoids hardcoded deprecated model names and guarantees cited educational answers even on 429/5xx/timeout outages (`eval_generation.py`: 91.67% faithfulness, 100% citations, 100% script match) |
| 2026-12-01 | Add HTTP security headers (`nosniff`, `DENY`, `Referrer-Policy`, `CSP`), admin rate limiting, header-based `x-goog-api-key` in `HostedGeminiEmbedder`, and deterministic `open_connection` close | Closes pre-deploy security and Windows/WAL handle-leak findings while keeping `/docs` functional and `/api/nonexistent` 404 envelopes intact |
| 2026-12-01 | Enable native Odia (`or`) TTS via configurable Gemini TTS (`TTS_GEMINI_MODEL`) returning `audio/wav`, alongside `gTTS` MP3 for `en`/`hi`/`bn`/`te`/`ta` and strict per-language frontend/backend audio isolation | Provides real Odia audio without the v1 Devanagari phonetic hack, reuses existing `GEMINI_API_KEY` + `httpx` with zero new dependencies, and prevents cross-language playback or double-voice overlap |

## Open questions (carry from PRD)
1. Embedding provider for Odia quality (resolved in Phase 4: `local` with concept bridging achieves 100% Odia Recall@5 and 1.00 MRR).
2. Verified Odia voice availability (resolved: Gemini native TTS configured via `TTS_GEMINI_MODEL` in `config/languages.yaml`).
3. Reviewers for bn, te, ta.
4. State-specific ambulance numbers.

## Known risks to watch
- Hosted free tiers may sleep or lose disk; confirm behaviour in Phase 11.
- Model names and quotas change; keep them in environment variables and verify in the provider console before each release.
