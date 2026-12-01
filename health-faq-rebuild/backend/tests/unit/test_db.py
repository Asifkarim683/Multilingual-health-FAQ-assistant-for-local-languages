"""Unit tests for SQLite WAL connection, migrations runner, and constraints."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest
from app.db.connection import get_connection, run_migrations


def test_migrations_create_tables_and_are_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"

    applied_first = run_migrations(db_path)
    assert applied_first == [1]

    applied_second = run_migrations(db_path)
    assert applied_second == []

    with get_connection(db_path) as conn:
        journal = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        fk_enabled = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        assert str(journal).lower() == "wal"
        assert fk_enabled == 1

        tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert {"schema_migrations", "query_logs", "feedback"}.issubset(tables)


def test_schema_constraints_and_feedback_cascade(tmp_path: Path) -> None:
    db_path = tmp_path / "constraints.db"
    run_migrations(db_path)
    now = datetime.now(UTC).isoformat()

    with get_connection(db_path) as conn:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO query_logs (
                    request_id, created_at, language_requested, language_resolved,
                    status, generation_mode, question_length, latency_ms, kb_version
                ) VALUES ('r1', ?, 'en', 'en', 'invalid_status', 'none', 10, 5, '1')
                """,
                (now,),
            )

        conn.execute(
            """
            INSERT INTO query_logs (
                request_id, created_at, language_requested, language_resolved,
                status, generation_mode, question_length, latency_ms, kb_version
            ) VALUES ('r1', ?, 'en', 'en', 'ok', 'llm', 20, 100, '2026-12-01.1')
            """,
            (now,),
        )
        conn.execute(
            """
            INSERT INTO feedback (request_id, rating, reason, created_at, updated_at)
            VALUES ('r1', 'up', NULL, ?, ?)
            """,
            (now, now),
        )
        conn.execute("DELETE FROM query_logs WHERE request_id = 'r1'")
        remaining = conn.execute("SELECT COUNT(*) FROM feedback").fetchone()[0]
        assert remaining == 0
