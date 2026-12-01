# Technical Requirements Document / Architecture (v2)

Version: 2.0.0-draft
Related: PRD.md, schema.md, openapi.yaml, CLAUDE.md

## 1. Decision summary

| Area | Decision |
|---|---|
| Backend | Python 3.13, FastAPI, Pydantic v2, Uvicorn |
| Frontend | React 18, Vite, Tailwind CSS 3, lucide-react |
| Retrieval | Hybrid: multilingual dense embeddings + BM25, fused with Reciprocal Rank Fusion (RRF) |
| Vector store | In-process NumPy matrix saved to disk (corpus is under 1,000 chunks) |
| LLM | Gemini via REST, model names from environment, fallback chain, extractive fallback |
| Embeddings | Provider interface; default hosted API, local model for offline CI |
| Database | SQLite (WAL mode) for anonymous logs and feedback |
| Speech to text | Browser Web Speech API |
| Text to speech | gTTS server-side for verified languages; browser speechSynthesis fallback |
| Authentication | None for public endpoints; `X-Admin-Key` header for admin endpoints |
| Hosting | One Docker service on Render serving API and built frontend |
| CI | GitHub Actions: lint, tests, retrieval eval smoke, frontend build |

## 2. System architecture

```mermaid
flowchart TD
    UI["React SPA"] -->|"POST /api/ask"| API["FastAPI"]
    API --> RL["Rate limiter"]
    RL --> LANG["Language resolver"]
    LANG --> NORM["Query normaliser"]
    NORM --> SAFE1{"Safety pre-check: emergency, dosage, diagnosis"}
    SAFE1 -->|"triggered"| FIXED["Fixed localized response (no LLM)"]
    SAFE1 -->|"pass"| CACHE{"Answer cache"}
    CACHE -->|"hit"| OUT["Response"]
    CACHE -->|"miss"| RET["Hybrid retrieval"]
    RET --> GATE{"Confidence gate"}
    GATE -->|"low"| FIXED
    GATE -->|"ok"| GEN["Grounded generation"]
    GEN --> CHECK["Language and citation checks"]
    CHECK --> LOG["Anonymous log to SQLite"]
    LOG --> OUT
```

Rules that follow from the diagram:
- Safety runs before the cache and before retrieval. A cache hit can never bypass safety.
- Emergency and refusal responses are fixed templates from `config/languages.yaml`. The LLM is not called.
- Generation receives only the pruned retrieved passages, never the open web.

## 3. Components

### 3.1 Backend modules (`backend/app/`)
| Module | Responsibility |
|---|---|
| `main.py` | App factory, lifespan (load index, init DB), static frontend mount |
| `api/` | Routers and Pydantic schemas (`ask`, `feedback`, `languages`, `health`, `sources`, `audio`, `admin`) |
| `core/` | Settings (pydantic-settings), logging, request id middleware, rate limiter, errors |
| `safety/` | `emergency.py`, `dosage_diagnosis.py`, `confidence.py`, `guardrails.py` |
| `retrieval/` | `normalizer.py`, `embedder.py`, `bm25.py`, `store.py`, `fusion.py` |
| `generation/` | `prompt.py`, `llm.py` (providers), `generator.py`, `extractive.py`, `verify.py` |
| `ingestion/` | `manifest.py`, `cleaner.py`, `chunker.py`, `build_index.py` |
| `speech/` | `tts.py` (synthesis and cache), voice support table |
| `db/` | `connection.py`, `migrations/*.sql`, repository functions |

### 3.2 Frontend (`frontend/src/`)
`components/` (ChatThread, Composer, AnswerCard, EmergencyCard, RefusalCard, CitationList, LanguageSwitcher, AudioPlayer, MicButton, FeedbackButtons, AboutModal), `hooks/` (useAsk, useSpeechRecognition, useAudio, useLanguage), `lib/` (api client, markdown-subset renderer), `i18n/` (UI strings fetched from `/api/languages`), `styles/` (Tailwind config and tokens from `design.md`).

## 4. Retrieval design

1. Normalise query (NFC, typo fix, colloquial expansion). Keep original and normalised versions.
2. Dense search: embed the normalised query, cosine similarity against the chunk matrix.
3. Sparse search: Okapi BM25 over Unicode-aware tokens (letters, combining marks, numbers).
4. Fuse the two ranked lists with RRF (k = 60). Prefer chunks whose language matches the resolved language; fall back to other languages only when fewer than `top_k` exist.
5. Confidence gate uses the dense cosine score of the best chunk, not the RRF score (RRF scores are rank-based and not comparable to a threshold). The threshold is calibrated on the evaluation set and stored in configuration.
6. Context pruning: keep at most 3 chunks within a relative score margin of the best one.

Embedding provider decision (recorded after Phase 4 benchmark):
- Both `local` (`char-wb-tfidf-3-5` + concept bridging) and `hosted` (`gemini-embedding-001`, 3072-dim) sit behind `EmbeddingProvider` in `backend/app/retrieval/embedder.py`.
- Phase 4 evaluation (`scripts/eval_retrieval.py --compare` on `calibration.jsonl` and `retrieval.jsonl`):
  - `local`: calibrated threshold `0.22`; Recall@5 `100.0%` across all 6 languages (`en`, `hi`, `or`, `bn`, `te`, `ta`); MRR `0.9783`; false refusal `0.0%`; out-of-scope leakage `0.0%`.
  - `hosted`: calibrated threshold `0.60`; Recall@5 `100.0%` across all 6 languages; MRR `0.9806`; false refusal `0.0%`; out-of-scope leakage `0.0%`; free-tier rate limit is 100 RPM.
- Locked default: **`local`** (`EMBEDDING_PROVIDER=local`, `CONFIDENCE_THRESHOLD=0.22`) for zero API quota failures, sub-5ms latency, and CI parity; `hosted` (`gemini-embedding-001`, threshold `0.60`) remains switchable via settings.

## 5. Generation design

- Prompt includes a system prompt, the target language, and numbered passages. Rules: answer only from passages, cite with `[n]`, summary first, short sections, no dosages or diagnoses, say so when passages do not cover the question.
- Provider chain from environment: primary model, then fallback models, tried in order on HTTP 429, 5xx, or timeout. Model names are never hardcoded.
- Extractive fallback: if every provider fails, return the most relevant sentences from the passages with citations and `generation_mode: "extractive"`. The UI shows a small notice that this is a simplified answer.
- Post-checks: script check against the target language, every `[n]` maps to a returned citation, answer is non-empty. A failed check triggers one retry, then the extractive fallback.
- Parameters: low temperature (0.2), output cap from configuration, request timeout 20 s.

## 6. Third-party services

| Service | Use | Failure behaviour |
|---|---|---|
| Gemini API (generation) | Answer generation | Fallback chain, then extractive |
| Hosted embedding API | Corpus and query vectors | Fall back to local embedder or BM25-only with a degraded flag |
| gTTS / Gemini TTS | MP3 audio (`en`/`hi`/`bn`/`te`/`ta`) or WAV audio (`or`) | Return 503, client falls back to browser speech synthesis or shows Audio unavailable |
| Browser Web Speech API | Voice input | Feature-detected; mic hidden when unsupported |
| Google Fonts | Fonts | System font fallback |

Note: gTTS is an unofficial wrapper and may break or change terms. It is isolated in `speech/tts.py` so it can be replaced by an official TTS API.

## 7. Authentication and access control

- Public endpoints (`/api/ask`, `/api/languages`, `/api/health`, `/api/feedback`, `/api/sources`, audio) need no login. There are no user accounts.
- Admin endpoints require header `X-Admin-Key` matching `ADMIN_API_KEY`. Compare with a constant-time function. If the variable is unset, admin routes return 404.
- CORS: same-origin in production (frontend served by the API). In development allow `http://localhost:5173` only.
- Rate limiting: sliding window per client IP, default 20 requests per minute on `/api/ask` and 60 per minute elsewhere. Client IP is read from `X-Forwarded-For` only when `TRUST_PROXY=true`.

## 8. Privacy and data handling

- No raw question text, no IP address, and no free text feedback is stored.
- Logged fields: request id, timestamps, language, status, question length, citation count, top score, latency, model, cache hit.
- Question text is sent to the LLM and embedding provider for processing. The About screen discloses this.
- Log retention: 90 days, enforced by a scheduled cleanup (see README).

## 9. Hosting and environments

| Environment | Setup |
|---|---|
| Local | Uvicorn on 8000, Vite dev server on 5173 with `/api` proxy |
| CI | GitHub Actions, `LLM_PROVIDER=mock` for unit tests, local embedder |
| Production | Render Docker web service, port from `$PORT`, health check `/api/health` |

- Docker build: install backend dependencies, build the frontend, run index build, copy artifacts. The image contains the built index so cold start is fast.
- SQLite lives on a mounted disk when available. On free tiers with ephemeral disk, logs are not durable; this is accepted for v1 and documented in the README.
- Secrets are set in the Render dashboard, never committed.

## 10. Non-functional requirements

| Area | Requirement |
|---|---|
| Performance | p95 under 8 s with LLM; retrieval under 200 ms; frontend bundle under 250 KB gzipped (excluding fonts) |
| Availability | Single instance; graceful degradation to extractive answers |
| Accessibility | WCAG 2.1 AA targets; keyboard operable; screen reader labels |
| Security | Input validation, output rendered through a safe markdown subset (no raw HTML), dependency audit in CI, prompt-injection tests |
| Observability | JSON logs with request id; `/api/health` reports KB version and LLM configured flag |
| Maintainability | Type hints, linting (ruff, eslint), tests for every module |

## 11. Repository layout

```
health-faq/
  README.md  CLAUDE.md  .env.example  Dockerfile  docker-compose.yml  render.yaml
  config/            languages.yaml, safety/*.yaml
  data/              sources/ (documents + manifest.yaml), processed/, eval/
  docs/              PRD.md TRD.md APP_FLOW.md design.md schema.md tracker.md testing.md openapi.yaml
  backend/           app/ (see 3.1), tests/, pyproject.toml
  frontend/          src/ (see 3.2), package.json, vite.config.js, tailwind.config.js
  scripts/           build_index.py, run_eval.py, backup_db.py
```

## 12. Architecture decision records (short)

1. Hybrid retrieval over a pure LLM approach: keeps answers grounded and auditable.
2. In-process vector store: corpus is tiny; a vector database adds cost and operations with no benefit. Revisit above 10,000 chunks.
3. Single deployable service: no CORS, one URL, simpler rollback.
4. SQLite for logs: sufficient for anonymous counters; move to Postgres if durability or multiple instances are needed.
5. Fixed safety templates: medical safety text must be reviewed by humans, so it is data in YAML, not LLM output.
