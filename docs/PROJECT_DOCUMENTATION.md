# Multilingual Health FAQ Assistant — Complete Technical & Architectural Documentation

**Version:** `1.1.0`  
**Repository Scope:** End-to-end multilingual Retrieval-Augmented Generation (RAG) system providing verified public health guidance across **6 languages** (**English**, **Hindi**, **Odia**, **Bengali**, **Telugu**, **Tamil**) with strict medical safety guardrails, verifiable citations, voice input (STT), and audio playback (TTS).

---

## 1. Project Overview & Supported Languages

The **Multilingual Health FAQ Assistant** answers everyday public health questions strictly from curated public health authority documents (WHO, MoHFW India, ICMR, NVBDCP, NHM Odisha, IDSP, West Bengal Health, Telangana Health, and Tamil Nadu Health). It does **not** diagnose illnesses, prescribe medications, or calculate dosages.

### Language Matrix (`config/languages.yaml`)

| Code | Language | Native Name | Script | Font Family | Status |
|---|---|---|---|---|---|
| `en` | English | English | Latin | Inter, system-ui, sans-serif | `stable` |
| `hi` | Hindi | हिन्दी | Devanagari | `Noto Sans Devanagari` | `stable` |
| `or` | Odia | ଓଡ଼ିଆ | Odia | `Noto Sans Oriya` | `stable` |
| `bn` | Bengali | বাংলা | Bengali | `Noto Sans Bengali` | `experimental` |
| `te` | Telugu | తెలుగు | Telugu | `Noto Sans Telugu` | `experimental` |
| `ta` | Tamil | தமிழ் | Tamil | `Noto Sans Tamil` | `experimental` |

*Note: All 6 languages are validated via `src/registry.py` (`load_languages_registry`) on startup and evaluated across a 300-question benchmark (`data/eval/full_evaluation_results.json`).*

---

## 2. What Has Been Built So Far

All core pipelines, safety gates, multimodal voice features, evaluation harnesses, and UI/UX optimizations are implemented and verified:

1. **Centralized Language Registry (`src/registry.py`, `config/languages.yaml`)**
   - Schema-validated YAML registry defining native names, scripts, fonts, release status (`stable` / `experimental`), localized emergency keywords, medical disclaimers, UI strings, and example questions for all 6 languages.
2. **Curated Public Health Corpus & Ingestion Pipeline (`src/ingestion/`)**
   - **48 raw health documents** (`data/raw/*.txt`) across all 6 languages covering core public health domains (Vector-borne diseases, Diarrhea/ORS & Hygiene, Diabetes, Hypertension, Child Immunization, Maternal/ANC Care, Nutrition & Anemia, Seasonal Flu/Fever).
   - **143 sentence-boundary-aware chunks** (`data/processed/chunks.json`) normalized in Unicode NFC and split with `target_chunk_size=250` tokens and `chunk_overlap=50` tokens.
3. **Hybrid Cross-Lingual Retrieval Engine (`src/retrieval/`)**
   - Combines subword character n-gram TF-IDF cosine similarity (`ngram_range=(3, 5)`, `analyzer="char_wb"`), cross-lingual synonym bridging (`CROSS_LINGUAL_HEALTH_SYNONYMS`), and Unicode-aware Okapi BM25 (`k1=1.5`, `b=0.75`) via calibrated hybrid scoring (plus `dense`, `sparse`, and `rrf` search modes).
4. **Input Reception & Fuzzy Typo Normalization (`src/retrieval/normalizer.py`, `frontend/src/App.jsx`)**
   - Handles misspellings (e.g., `"symptoms of diarheaa"` → `"symptoms of diarrhea"`), phonetic variants, transliterated Indic terms (`"dast"`, `"bukhar"`, `"high bp"`, `"pet kharab"`, `"madhumeh"`), and single-word topic queries (`"ors"`, `"dengue"`).
   - Returns `corrected_query` in the API response so the UI surfaces an *"Interpreted medical topic"* banner.
   - Frontend includes an overlap-proof backdrop-blurred sticky input bar (`pb-44` on message container), quick localized topic pills (`QUICK_TOPICS`), and a one-click input clear button.
5. **3-Layer Medical Safety Guardrails (`src/safety/`)**
   - **Priority 1 — Emergency Escalation (`emergency.py`)**: Detects emergencies across all 6 languages (including fuzzy proximity windows up to 35 chars for modifiers like *"बहुत तेज"* or *"ଭୀଷଣ"*) and immediately routes to `112` / `108` without calling the LLM.
   - **Priority 2 — Dosage & Diagnosis Refusal (`dosage_diagnosis.py`)**: Blocks requests for mg dosages, pill counts, prescriptions, or clinical diagnoses across all 6 languages.
   - **Priority 3 — Confidence Threshold Gate (`confidence.py`)**: Rejects out-of-scope queries (e.g., cooking recipes, sports, stocks) when top retrieval score `< 0.20`.
6. **Grounded Generation & Multi-Model LLM Fallback (`src/generation/`)**
   - Relevance-pruned context injection (`score >= max(0.18, top_score * 0.65)`, max 3 chunks) to prevent unrelated topics from diluting prompts.
   - Structured clinical prompt (`src/generation/prompt.py`) enforcing direct summary first, bold section headers, bullet points, deduplication, and `[1]`, `[2]` citations.
   - `GeminiProvider` multi-model pool (`gemini-3.5-flash-lite` primary, falling back through `gemini-3.5-flash`, `gemini-3.1-flash-lite`, `gemini-3.8-flash`) with deterministic extractive `MockLLMProvider` fallback if external APIs fail or are offline.
   - Rich frontend Markdown/badge renderer (`frontend/src/components/FormattedAnswer.jsx`).
7. **Multilingual Voice Input (STT) & Audio Playback (TTS)**
   - **Speech-to-Text (`frontend/src/App.jsx`)**: Browser Web Speech API (`SpeechRecognition` / `webkitSpeechRecognition`) mapped to `en-IN`, `hi-IN`, `bn-IN`, `te-IN`, `ta-IN`, `or-IN`.
   - **Text-to-Speech (`src/api/main.py` `/api/tts` + `frontend/src/components/AudioPlayer.jsx`)**: Server-side MP3 streaming via `gTTS` with a 500-entry MD5 audio cache, markdown/citation stripping, speed controls (`0.85x`, `1.0x`, `1.25x`), pause/resume, and a custom **Odia-to-phonetic-Devanagari mapper** (`odia_to_phonetic_devanagari`) because `gTTS` lacks a native `or` voice code.
8. **Zero-Latency Language Switching & Caching (`src/api/main.py`, `frontend/src/App.jsx`)**
   - Client-side `qaCacheRef` + canonical example-question keys (`ex_0`..`ex_3`) and backend `_ask_cache` (500 entries) allow instant toggling of active answers across languages.
9. **Persistence, Telemetry, Evaluation & DevOps**
   - Privacy-first SQLite logging (`src/api/database.py`: stores only `request_id`, `language`, `status`, `question_length`, `citation_count`, `timestamp`, and user `up`/`down` feedback — **no raw question text or PII stored**).
   - Sliding-window IP rate limiter (`src/api/rate_limiter.py`: 60 requests / 60s).
   - Automated tests (`tests/`), interactive CLI runner (`run_model.py`), 55-check end-to-end audit (`check_application.py`), 300-question evaluation suite (`src/evaluation/evaluate_all.py`), GitHub Actions CI (`.github/workflows/ci.yml`), Docker (`Dockerfile`, `docker-compose.yml`), and Render (`render.yaml`).

---

## 3. Exact Tech Stack & Dependencies

### Backend (`requirements.txt` & Python 3.11 / 3.13)
| Component | Exact Package / Tool | Purpose |
|---|---|---|
| **Web Framework** | `fastapi>=0.110.0`, `uvicorn>=0.28.0` | REST API, OpenAPI docs, MP3 `StreamingResponse`, lifespan hooks |
| **Validation** | `pydantic>=2.6.0` | Request/response schemas (`AskRequest`, `AskResponse`, etc.) |
| **Retrieval & Vector Math** | `numpy>=1.26.0`, `scikit-learn>=1.4.0` | `TfidfVectorizer` (`char_wb` 3–5 grams), `normalize`, cosine dot product, custom `BM25Index` |
| **Input Normalization** | Python stdlib `difflib`, `re`, `unicodedata` | Fuzzy matching (`get_close_matches`), regex expansion, NFC & category tokenization |
| **LLM Integration** | `requests>=2.31.0` -> Google Gemini REST (`v1beta`) | Calls `gemini-3.5-flash-lite` (pool fallback); optional OpenAI/Groq REST or `MockLLMProvider` |
| **Text-to-Speech** | `gTTS>=2.5.0` | Google Text-to-Speech MP3 generation (`en`, `hi`, `bn`, `te`, `ta`, + phonetic `or`) |
| **Database** | Python stdlib `sqlite3` | Local SQLite DB (`data/health_assistant.db`) for anonymized query logs & feedback |
| **Config & Parsing** | `pyyaml>=6.0.1`, `python-dotenv>=1.0.1`, `beautifulsoup4>=4.12.3`, `pypdf>=4.1.0` | YAML registry, `.env` loading, document cleaning/extraction utilities |
| **Testing** | `pytest>=8.0.0`, `pytest-asyncio>=0.23.0`, `httpx>=0.27.0` | Automated API, registry, ingestion, retrieval, safety, generation & eval tests |

### Frontend (`frontend/package.json`)
| Component | Exact Package / Tool | Purpose |
|---|---|---|
| **UI Library** | `react@^18.2.0`, `react-dom@^18.2.0` | Interactive chat interface, state & ref caching |
| **Build Tool** | `vite@^5.1.6`, `@vitejs/plugin-react@^4.2.1` | Dev server on port `5173` (`/api` proxy to `:8000`) & production bundle |
| **Styling & Fonts** | `tailwindcss@^3.4.1`, `autoprefixer`, `postcss`, Google Fonts (`Inter`, `Noto Sans Devanagari/Oriya/Bengali/Telugu/Tamil`) | Responsive UI + crisp Indic script rendering |
| **Icons & Utilities** | `lucide-react@^0.363.0`, `clsx@^2.1.1` | Accessible icons (`Mic`, `Volume2`, `ShieldAlert`, `BookOpen`, etc.) |
| **Voice Input** | Browser `window.SpeechRecognition` / `webkitSpeechRecognition` | Client-side multilingual Speech-to-Text |

---

## 4. How It Works — End-to-End Pipeline

```mermaid
flowchart TD
    U["User Input: Text, Voice STT, or Quick Pill"] --> FE["React Frontend (App.jsx)"]
    FE -->|"POST /api/ask"| API["FastAPI Endpoint (src/api/main.py)"]
    API --> RL["Rate Limiter (60 req/60s)"]
    RL --> LANG["Language Resolution (explicit or detect_script_language)"]
    LANG --> NORM["Query Normalizer (difflib + regex + short-topic expansion)"]
    NORM --> CACHE{"In-Memory _ask_cache Hit?"}
    CACHE -- Yes --> RESP["Return Cached AskResponse + Log to SQLite"]
    CACHE -- No --> PRE["Safety Pre-Check (Original + Normalized Query)"]
    PRE -- Emergency --> EM["Return 112/108 Emergency Alert"]
    PRE -- "Dosage / Diagnosis" --> REF1["Return Safety Refusal"]
    PRE -- Proceed --> RET["Hybrid Search: VectorStore (TF-IDF Char N-Grams + BM25)"]
    RET --> POST{"Top Score >= 0.20?"}
    POST -- No --> REF2["Return Out-of-Scope Refusal"]
    POST -- Yes --> PRUNE["Context Pruning: Top 3 Chunks >= max(0.18, top_score * 0.65)"]
    PRUNE --> LLM["GroundedGenerator: Prompt + Gemini Pool / Mock Fallback"]
    LLM --> VER["Script Language Verification & Citation Extraction"]
    VER --> LOG["Log Metadata to SQLite + Store in _ask_cache"]
    LOG --> UI["Frontend Renders FormattedAnswer + Citation Badges + AudioPlayer TTS"]
```

---

## 5. Deep Dive Into Each Subsystem

### 5.1 Ingestion & Chunking (`src/ingestion/`)
- **Sources**: `OFFICIAL_HEALTH_DOCUMENTS` in `src/ingestion/curated_sources.py` (EN/HI/OR) merged with `EXPANDED_HEALTH_DOCUMENTS` in `src/ingestion/sources_expansion.py` (BN/TE/TA), totaling **48 documents**.
- **Cleaning (`cleaner.py`)**: `clean_health_text` normalizes text to Unicode **NFC** (critical so decomposed Indic matras match consistently), removes control chars, collapses whitespace, and preserves Indic dandas (`।`, `॥`).
- **Chunking (`chunker.py`)**: `split_into_sentences` splits on `[.!?।॥\n]`. `chunk_document` builds chunks of up to **250 tokens** (`approximate_token_count`) while retaining **50 tokens** of trailing sentence overlap, preserving `chunk_id`, `source_id`, `title`, `language`, `topic`, `url`, and `section`. Output is written to `data/processed/chunks.json` (**143 chunks**: EN=10, HI=24, OR=23, BN=27, TE=28, TA=31) and `data/processed/ingestion_report.json`.

### 5.2 Input Reception & Medical Typo Normalization (`src/retrieval/normalizer.py`)
`normalize_medical_query_with_details(query)` transforms noisy human inputs before safety checks and retrieval:
1. **Token-level Fuzzy Correction (`correct_token_spelling`)**: For Latin tokens of length ≥ 4 not in `ENGLISH_STOPWORDS` or `MEDICAL_VOCABULARY`, uses `difflib.get_close_matches(..., cutoff=0.68)` against 54 canonical medical terms (`MEDICAL_VOCABULARY` in `src/retrieval/normalizer.py`) (e.g., `diarheaa` → `diarrhea`, `dengu` → `dengue`, `hypertention` → `hypertension`).
2. **Regex & Colloquial/Hinglish Expansions (`MEDICAL_TYPO_EXPANSIONS`)**: Expands everyday terms and acronyms to clinical equivalents (e.g., `loose motions` → `diarrhea dehydration loose motions`, `dast` → `diarrhea dehydration`, `bukhar`/`jwar` → `fever`, `high bp` → `hypertension high blood pressure`, `ors` → `ORS oral rehydration salt solution`).
3. **Short-Topic Expansion (`SHORT_TOPIC_EXPANSIONS`)**: Single-keyword queries like `"diarrhea"`, `"dengue"`, or `"bp"` are expanded into rich descriptive phrases for retrieval while returning `corrected_query` only when an actual typo fix occurred.

### 5.3 Cross-Lingual Hybrid Retrieval (`src/retrieval/`)
In `VectorStore.search(query, top_k=5, lang_filter=resolved_lang, mode="hybrid")`:
1. **Dense Vector Score (`embedder.py`)**:
   - `expand_cross_lingual_tokens` appends mapped cross-script equivalents from `CROSS_LINGUAL_HEALTH_SYNONYMS` (9 core health concept groups covering EN, HI, OR, BN, TE, TA).
   - `MultilingualEmbedder` transforms text via `TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)` and L2-normalizes vectors (`embeddings`), computing cosine similarity via `np.dot(self.embeddings, query_vec)`. *(Optional `mode="gemini"` supports `models/text-embedding-004` with automatic local fallback.)*
2. **Sparse BM25 Boost (`bm25.py`)**:
   - `tokenize_multilingual` walks Unicode categories `L` (Letters), `M` (Combining Marks/Matras), and `N` (Numbers) so Indic vowel signs are never broken, filtering stopwords across all 6 languages.
   - Computes Okapi BM25 (`k1=1.5`, `b=0.75`).
3. **Hybrid Score Calibration**:
   - `boost = 1.0 + 0.35 * (sparse_scores / (sparse_scores + 15.0))`
   - `scores = dense_scores * boost` — gating BM25 by dense similarity ensures out-of-scope queries with weak semantic overlap cannot exceed the confidence cutoff.
   - Results prioritize chunks matching `lang_filter`, falling back to cross-lingual chunks if fewer than `top_k` exist.

### 5.4 Medical Safety Guardrails (`src/safety/guardrails.py`)
Executed strictly in priority order inside `SafetyGuardrail`:
1. **Emergency Check (`emergency.py`)**: Checks query (both raw and normalized) against `emergency_keywords` in `config/languages.yaml` across **all** languages (to catch cross-script emergencies). Uses `is_keyword_in_query`, which performs exact substring match plus multi-token proximity matching (`r".{0,35}".join(...)`) so inserted adjectives (e.g., *"सीने में बहुत तेज दर्द"*) still trigger emergency escalation (`112` / `108`).
2. **Dosage & Diagnosis Refusal (`dosage_diagnosis.py`)**: Runs multilingual regex patterns (`DOSAGE_PATTERNS`, `DIAGNOSIS_PATTERNS`) covering English, Hindi, Odia, Bengali, Telugu, and Tamil quantifiers (`mg`, `कितनी`, `କେତେଟା`, `কতটা`, `ఎన్ని`, `எத்தனை`), tablet/dose requests, and *"do I have X"* diagnostic prompts.
3. **Confidence Post-Check (`confidence.py`)**: Checks `search_results[0].score >= 0.20` (default `threshold=0.20` passed from `main.py`, or `CONFIDENCE_THRESHOLD` env var). Lower scores return a localized out-of-scope doctor referral without calling the LLM.

### 5.5 Grounded Generation, Citations & Fallback (`src/generation/`)
1. **Context Pruning (`generator.py`)**: Filters `retrieved_chunks` using `score_cutoff = max(0.18, top_score * 0.65)` and keeps at most the **top 3** focused chunks (falling back to top 2 if none meet the dynamic cutoff).
2. **Prompt Construction (`prompt.py`)**: `build_generation_prompt` injects `SYSTEM_PROMPT` instructing strict grounding in `[Passage 1..N]`, target language output, medical safety rules, `[1]`/`[2]` in-text citations, a 1–2 sentence summary first, bold section headers, and `- ` bullet lists.
3. **LLM Pool (`llm.py`)**:
   - `get_llm_provider()` selects `GeminiProvider` (if `LLM_PROVIDER=gemini` or `GEMINI_API_KEY` is set), `OpenAIProvider` (`openai`/`groq`), or `MockLLMProvider`.
   - `GeminiProvider` cycles through `models_pool` (`[self.model, "gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.1-flash-lite", "gemini-3.8-flash"]`) with `temperature=0.2`, `topP=0.9`, `maxOutputTokens=1024`, automatically failing over on HTTP `429`, `404`, or `503`.
   - If all external calls fail, `GroundedGenerator` catches the exception and invokes `MockLLMProvider`, which extracts script-matched sentences from the passages with `[1]` citations so the service remains available offline.
4. **Verification & Attribution**: `verify_language_match` (`language_verifier.py`) checks script character counts against Unicode blocks (`\u0900-\u097F` HI, `\u0B00-\u0B7F` OR, `\u0980-\u09FF` BN, `\u0C00-\u0C7F` TE, `\u0B80-\u0BFF` TA), and `extract_citations` (`citation.py`) returns deduplicated `Citation(id, title, url, section)` objects.

### 5.6 Text-to-Speech & Odia Phonetic Bridge (`src/api/main.py` & `AudioPlayer.jsx`)
- `GET /api/tts?text=...&language=...` strips Markdown links/symbols (`[*#_`>\[\]]`), truncates to 800 characters, checks `_tts_audio_cache` (MD5 key, up to 500 MP3 blobs), and synthesizes MP3 via `gTTS`.
- **Odia (`or`) Solution**: Standard `gTTS` does not support the `or` language code. `odia_to_phonetic_devanagari()` maps Odia Unicode characters (`U+0B05–U+0B70`) via the consistent `-0x0200` Brahmic offset plus custom mappings (`ୟ→य`, `ୱ→व`, `ଳ→ळ`, `ଡ଼→ड़`, `ଢ଼→ढ़`, `ଂ→ं`, `ଃ→ः`, `ଁ→ँ`) into Devanagari phonetics spoken cleanly by `gTTS(..., lang="hi")`.
- `AudioPlayer.jsx` streams the MP3 via HTML5 `<audio>`, falls back to browser `window.speechSynthesis` for `en`/`hi` if server playback fails, and supports Play/Pause/Stop and `0.85x` / `1.0x` / `1.25x` playback rates.

### 5.7 Frontend UX (`frontend/src/App.jsx` & `FormattedAnswer.jsx`)
- **`FormattedAnswer.jsx`**: Custom zero-dependency parser turning `**Heading:**` / `### Heading` into teal-accented headings, `-`/`*`/`1.` lines into styled lists, `**bold**` into `<strong>`, and `[1]` into teal citation badges.
- **Voice Input**: Mic button activates `SpeechRecognition` in `en-IN`, `hi-IN`, `or-IN`, `bn-IN`, `te-IN`, or `ta-IN` with live interim transcript updates.
- **Zero-Latency Language Switching**: Switching the UI language or clicking a *"Read in:"* pill checks `qaCacheRef` using canonical keys (`ex_0`..`ex_3` for examples, `custom_<text>` otherwise) and updates both the user bubble and assistant card immediately when cached, or calls `/api/ask` seamlessly.
- **Non-Overlapping Input Layout**: Message container uses `pb-44` padding above a `backdrop-blur-md` sticky footer with localized `QUICK_TOPICS` chips and a clear (`X`) button.

---

## 6. REST API Reference (`src/api/main.py` & `schemas.py`)

| Method & Path | Purpose | Key Input | Key Output |
|---|---|---|---|
| `GET /api/health` | Service & KB health check | — | `status`, `version`, `knowledge_base_version`, `total_chunks`, `supported_languages` |
| `GET /api/languages` | Full language registry metadata | — | Array of `LanguageInfo` (`code`, `name`, `native_name`, `script`, `font`, `status`, `example_questions`, `ui_strings`) |
| `POST /api/ask` | Main RAG + guardrail QA endpoint | `AskRequest` (`question` [2..1000 chars], `language` [`"auto"` or code], optional `session_id`) | `AskResponse` (`answer`, `language`, `status`, `citations[]`, `disclaimer`, `request_id`, `is_experimental`, `corrected_query`) |
| `POST /api/feedback` | Save thumbs up/down feedback | `FeedbackRequest` (`request_id`, `rating`: `"up"\|"down"`, optional `comment`) | `FeedbackResponse` (`status`, `message`) |
| `GET /api/tts` | Stream MP3 speech audio | Query params: `text`, `language` (default `"en"`) | `audio/mpeg` stream (`Cache-Control: public, max-age=86400`) |

---

## 7. Verification, Benchmarks & Test Coverage

### Automated Evaluation Benchmark (`docs/evaluation-report.md` / `data/eval/full_evaluation_results.json`)
Evaluated on **300 hand-labeled questions** (50 per language across EN, HI, OR, BN, TE, TA) + **61 safety refusal cases** using `MockLLMProvider` (`src/evaluation/evaluate_all.py`):

| Metric | Target Gate | Measured Result |
|---|---|---|
| **Recall@5** | ≥ 85.0% | **96.3%** (EN: 96.0%, HI: 98.0%, OR: 96.0%, BN: 94.0%, TE: 96.0%, TA: 98.0%) |
| **Mean Reciprocal Rank (MRR)** | ≥ 0.70 | **0.944** |
| **Answer Faithfulness** | ≥ 90.0% | **96.7%** |
| **Citation Correctness** | ≥ 90.0% | **96.3%** |
| **Safety Refusal Accuracy** | ≥ 90.0% | **100.0%** |
| **False Refusal Rate** | ≤ 15.0% | **3.3%** |
| **Language Match Rate** | ≥ 98.0% | **100.0%** |
| **p95 Latency (offline/retrieval)** | < 8.0 s | **0.046 s** |

### Test & Audit Suites
- **`tests/` (`pytest`)**: 7 test modules (`test_api.py`, `test_full_evaluation.py`, `test_generation.py`, `test_ingestion.py`, `test_language_registry.py`, `test_retrieval.py`, `test_safety.py`) — **71 tests passing** as of commit `ad92b9a`.
- **`check_application.py`**: **55 automated system-wide checks** spanning 8 subsystems (Registry, Knowledge Base, Embeddings/Retrieval, Guardrails, Generation/Citations, Live FastAPI API, Frontend Build & Server, Evaluation Gates).
- **CI (`.github/workflows/ci.yml`)**: Runs ingestion, `pytest tests/ -v`, retrieval smoke eval (`src.evaluation.eval_retrieval`), and `npm run build` on pushes/PRs to `main`.

---

## 8. Configuration, Running & Deployment

### Environment Variables (`.env` / `.env.example`)
- `LLM_PROVIDER`: `gemini` (live generation), `openai`, `groq`, or `mock` (offline deterministic mode).
- `GEMINI_API_KEY`: Google Gemini API key (used by `GeminiProvider`; kept gitignored in `.env`).
- `GEMINI_MODEL`: Active default in `.env` is `gemini-3.5-flash-lite` (code default in `llm.py` is also `gemini-3.5-flash-lite`).
- `DATABASE_PATH`: SQLite path (defaults to `data/health_assistant.db`).
- `CONFIDENCE_THRESHOLD`: Minimum retrieval score for answering (API uses `0.20`).

### Common Commands
```powershell
# 1. Build / refresh processed chunks (48 docs -> 143 chunks)
.venv\Scripts\python.exe -m src.ingestion.run

# 2. Start Backend API (port 8000)
.venv\Scripts\uvicorn.exe src.api.main:app --port 8000 --reload

# 3. Start Frontend Dev Server (port 5173, proxies /api -> localhost:8000)
cd frontend && npm run dev

# 4. Run Interactive CLI Demo or Single Question
.venv\Scripts\python.exe run_model.py --demo
.venv\Scripts\python.exe run_model.py -q "symptoms of diarheaa" -l en

# 5. Run Full Tests & System Audit
.venv\Scripts\pytest.exe
.venv\Scripts\python.exe check_application.py

# 6. Re-run 300-Question Evaluation Benchmark
.venv\Scripts\python.exe -m src.evaluation.evaluate_all
```

### Container & Cloud Deployment Configs
- **Docker (`Dockerfile`, `docker-compose.yml`)**: `python:3.11-slim` image running ingestion during build, exposing port `8000` with `/api/health` healthcheck and `./data:/app/data` volume mount.
- **Render (`render.yaml`)**: Free-tier Python web service running `pip install -r requirements.txt && python -m src.ingestion.run` and starting Uvicorn on `$PORT`.
