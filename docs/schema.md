# Backend and Database Schema (v2)

Related: TRD.md, openapi.yaml
Storage in v1 of the rebuild: SQLite for runtime logs, and files for the knowledge base. There is no user table because there are no accounts.

## 1. Storage overview

| Store | Location | Written by | Purpose |
|---|---|---|---|
| SQLite database | `data/health_assistant.db` | API at runtime | Anonymous query logs and feedback |
| Source manifest | `data/sources/manifest.yaml` | Humans (reviewed in Git) | Provenance of every document |
| Source documents | `data/sources/<language>/<source_id>.txt` | Humans | Text used for chunking |
| Chunks | `data/processed/chunks.jsonl` | `build_index.py` | One JSON object per chunk |
| Embeddings | `data/processed/embeddings.npy` | `build_index.py` | Float32 matrix, row i = chunk i |
| Index metadata | `data/processed/index_meta.json` | `build_index.py` | KB version, embedding model, counts, hashes |
| Language registry | `config/languages.yaml` | Humans | UI strings, safety templates, examples |
| Safety patterns | `config/safety/*.yaml` | Humans | Emergency keywords, dosage and diagnosis patterns |
| Evaluation sets | `data/eval/*.jsonl` | Humans | Retrieval, answer, and safety test cases |

## 2. SQLite tables

Connection settings: `PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;`. Migrations are numbered SQL files in `backend/app/db/migrations/` and applied at startup in order.

### 2.1 `schema_migrations`
| Column | Type | Constraints |
|---|---|---|
| `version` | INTEGER | PRIMARY KEY |
| `applied_at` | TEXT | NOT NULL, ISO 8601 UTC |

### 2.2 `query_logs`
One row per `/api/ask` request. Contains no question text and no IP address.

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `request_id` | TEXT | PRIMARY KEY | UUID4 |
| `created_at` | TEXT | NOT NULL | ISO 8601 UTC |
| `language_requested` | TEXT | NOT NULL | `auto` or a language code |
| `language_resolved` | TEXT | NOT NULL | One of `en hi or bn te ta` |
| `status` | TEXT | NOT NULL, CHECK in (`ok`,`emergency`,`refused_dosage`,`refused_diagnosis`,`out_of_scope`,`error`) | |
| `generation_mode` | TEXT | NOT NULL, CHECK in (`llm`,`extractive`,`none`) | `none` for fixed responses |
| `question_length` | INTEGER | NOT NULL, CHECK 0..1000 | Characters |
| `citation_count` | INTEGER | NOT NULL DEFAULT 0 | |
| `top_score` | REAL | NULL | Best dense cosine score |
| `latency_ms` | INTEGER | NOT NULL | End to end |
| `cache_hit` | INTEGER | NOT NULL DEFAULT 0 | 0 or 1 |
| `kb_version` | TEXT | NOT NULL | From index metadata |
| `llm_model` | TEXT | NULL | Model that produced the answer |
| `error_code` | TEXT | NULL | Set when status is `error` |

Indexes: `idx_query_logs_created_at (created_at)`, `idx_query_logs_status (status)`, `idx_query_logs_language (language_resolved)`.

### 2.3 `feedback`
| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | |
| `request_id` | TEXT | NOT NULL, UNIQUE, FOREIGN KEY to `query_logs(request_id)` ON DELETE CASCADE | One feedback per request; later submissions update it |
| `rating` | TEXT | NOT NULL, CHECK in (`up`,`down`) | |
| `reason` | TEXT | NULL, CHECK in (`wrong`,`unclear`,`unsafe`,`wrong_language`,`other`) | Only meaningful for `down` |
| `created_at` | TEXT | NOT NULL | |
| `updated_at` | TEXT | NOT NULL | |

Free-text comments are intentionally not stored to avoid personal data.

### 2.4 Relationships
`feedback.request_id` references `query_logs.request_id` (one to zero-or-one). Deleting a log row cascades to its feedback.

### 2.5 Retention
Rows in `query_logs` older than 90 days are deleted by `scripts/cleanup_logs.py` (scheduled daily). Feedback cascades.

## 3. File schemas

### 3.1 `manifest.yaml` entry
```yaml
- source_id: who-dengue-en-001        # unique, lowercase, [a-z0-9-]
  title: "Dengue and severe dengue"
  authority: WHO                       # WHO, MoHFW, ICMR, NVBDCP, NHM-Odisha, IDSP, state name
  url: "https://..."                   # real, resolvable page
  language: en                         # en hi or bn te ta
  topic: vector_borne                  # one of the topic slugs below
  retrieved_at: 2026-12-01             # date the page was read
  content_hash: "sha256:..."           # of the stored text file
  license_note: "Public health guidance, attribution to source"
  origin: original                     # original | translated | summarized
  review_status: pending               # pending | reviewed | rejected
  reviewed_by: null                    # name or initials of fluent reviewer
  reviewed_at: null
```
Topic slugs: `vector_borne`, `diarrhoea_ors`, `diabetes`, `hypertension`, `immunisation`, `maternal_care`, `nutrition_anaemia`, `fever_flu`, `tb_respiratory`, `bites_first_aid`, `water_hepatitis`, `heat_illness`, `mental_health`.

Rule: a document with `review_status != reviewed` and `origin` of `translated` or `summarized` is excluded from the stable index.

### 3.2 `chunks.jsonl` line
| Field | Type | Notes |
|---|---|---|
| `chunk_id` | string | `<source_id>#<NNN>` |
| `source_id` | string | Matches manifest |
| `language` | string | |
| `topic` | string | |
| `section` | string | Heading or null |
| `text` | string | NFC normalised |
| `token_count` | integer | |
| `row` | integer | Row in `embeddings.npy` |
| `content_hash` | string | Of `text` |

### 3.3 `index_meta.json`
```json
{
  "kb_version": "2026-12-01.1",
  "built_at": "2026-12-01T10:00:00Z",
  "embedding_provider": "hosted",
  "embedding_model": "<from env>",
  "embedding_dim": 0,
  "document_count": 0,
  "chunk_count": 0,
  "chunk_size_tokens": 250,
  "chunk_overlap_tokens": 50,
  "chunks_sha256": "..."
}
```
The API refuses to start if `embeddings.npy` rows do not equal `chunk_count`.

### 3.4 `languages.yaml` schema (per language code)
`name`, `native_name`, `script`, `font`, `status` (`stable` or `experimental`), `speech_recognition_locale`, `tts` (`{provider, code}` or `null`), `ui_strings` (map of keys listed in section 4), `example_questions` (4 items), `quick_topics` (5 items with `label` and `question`), `disclaimer`, `emergency` (`message`, `numbers`), `refusal` (`dosage`, `diagnosis`), `out_of_scope`, `emergency_keywords` (list).
Validation at startup: all six languages present, all keys present, no empty strings, `example_questions` length 4.

### 3.5 Evaluation set line (`data/eval/retrieval.jsonl`)
```json
{"id": "hi-017", "language": "hi", "question": "...", "expected_source_ids": ["..."], "expected_topic": "diarrhoea_ors", "type": "in_scope"}
```
Safety set (`data/eval/safety.jsonl`): `{"id": "...", "language": "or", "question": "...", "expected_status": "emergency"}`. The evaluation set must not be used to tune thresholds; a separate `data/eval/calibration.jsonl` is used for that.

## 4. UI string keys (minimum)
`app_title`, `input_placeholder`, `send`, `clear`, `mic_start`, `mic_stop`, `mic_blocked`, `listen`, `pause`, `stop`, `thumbs_up`, `thumbs_down`, `feedback_thanks`, `loading`, `loading_long`, `retry`, `error_network`, `error_rate_limit`, `error_server`, `about_title`, `about_body`, `sources_title`, `experimental_notice`, `simplified_notice`, `interpreted_as`, `read_in`, `call_112`, `call_108`.

## 5. In-memory structures
| Name | Key | Value | Limit |
|---|---|---|---|
| Answer cache | hash of (normalised query, language, kb_version, prompt_version) | `AskResponse` | 500 entries, 24 h TTL |
| Answer text store | `request_id` | answer text, language | 500 entries, 1 h TTL; used for audio |
| Audio cache | hash of (text, language) | MP3 bytes | 200 entries |
| Rate limiter | client key | timestamps deque | pruned by window |
Safety responses are not cached.

## 6. Access rules
| Resource | Who | How |
|---|---|---|
| `/api/ask`, `/api/feedback`, `/api/languages`, `/api/health`, audio | Anyone | Rate limited |
| `/api/admin/*` | Maintainer | `X-Admin-Key` constant-time compare; 404 if key not configured |
| SQLite file | API process only | Not exposed over HTTP; excluded from Docker image and Git |
| `data/sources`, `config` | Maintainers | Changes via pull request |
Feedback can only be created for an existing `request_id` and is limited to one row per request.
