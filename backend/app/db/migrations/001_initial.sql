-- Initial SQLite schema for v2 (matches docs/schema.md section 2)

CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS query_logs (
    request_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    language_requested TEXT NOT NULL,
    language_resolved TEXT NOT NULL,
    status TEXT NOT NULL CHECK (
        status IN (
            'ok',
            'emergency',
            'refused_dosage',
            'refused_diagnosis',
            'out_of_scope',
            'error'
        )
    ),
    generation_mode TEXT NOT NULL CHECK (generation_mode IN ('llm', 'extractive', 'none')),
    question_length INTEGER NOT NULL CHECK (question_length BETWEEN 0 AND 1000),
    citation_count INTEGER NOT NULL DEFAULT 0,
    top_score REAL NULL,
    latency_ms INTEGER NOT NULL,
    cache_hit INTEGER NOT NULL DEFAULT 0,
    kb_version TEXT NOT NULL,
    llm_model TEXT NULL,
    error_code TEXT NULL
);

CREATE INDEX IF NOT EXISTS idx_query_logs_created_at ON query_logs (created_at);
CREATE INDEX IF NOT EXISTS idx_query_logs_status ON query_logs (status);
CREATE INDEX IF NOT EXISTS idx_query_logs_language ON query_logs (language_resolved);

CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT NOT NULL UNIQUE REFERENCES query_logs (request_id) ON DELETE CASCADE,
    rating TEXT NOT NULL CHECK (rating IN ('up', 'down')),
    reason TEXT NULL CHECK (reason IN ('wrong', 'unclear', 'unsafe', 'wrong_language', 'other')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
