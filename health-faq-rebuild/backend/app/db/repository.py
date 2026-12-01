"""Parameterized SQLite repository operations for anonymous query logs and feedback."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.api.schemas import AdminStats, FeedbackCounts, LatencyPercentiles
from app.db.connection import open_connection


def insert_query_log(
    db_path: Path,
    *,
    request_id: str,
    language_requested: str,
    language_resolved: str,
    status: str,
    generation_mode: str,
    question_length: int,
    citation_count: int,
    top_score: float | None,
    latency_ms: int,
    cache_hit: bool,
    kb_version: str,
    llm_model: str | None = None,
    error_code: str | None = None,
) -> None:
    """Persist an anonymous query execution row (zero question text or client IP)."""
    now_iso = datetime.now(UTC).isoformat()
    with open_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO query_logs (
                request_id, created_at, language_requested, language_resolved,
                status, generation_mode, question_length, citation_count,
                top_score, latency_ms, cache_hit, kb_version, llm_model, error_code
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                request_id,
                now_iso,
                language_requested,
                language_resolved,
                status,
                generation_mode,
                question_length,
                citation_count,
                top_score,
                latency_ms,
                1 if cache_hit else 0,
                kb_version,
                llm_model,
                error_code,
            ),
        )
        conn.commit()


def upsert_feedback(
    db_path: Path,
    *,
    request_id: str,
    rating: str,
    reason: str | None,
) -> str | None:
    """Insert or update single feedback row for request_id. Returns None if request unknown."""
    now_iso = datetime.now(UTC).isoformat()
    with open_connection(db_path) as conn:
        exists = conn.execute(
            "SELECT 1 FROM query_logs WHERE request_id = ?",
            (request_id,),
        ).fetchone()
        if exists is None:
            return None

        existing_fb = conn.execute(
            "SELECT id FROM feedback WHERE request_id = ?",
            (request_id,),
        ).fetchone()
        if existing_fb is None:
            conn.execute(
                """
                INSERT INTO feedback (request_id, rating, reason, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (request_id, rating, reason, now_iso, now_iso),
            )
            conn.commit()
            return "stored"

        conn.execute(
            """
            UPDATE feedback
            SET rating = ?, reason = ?, updated_at = ?
            WHERE request_id = ?
            """,
            (rating, reason, now_iso, request_id),
        )
        conn.commit()
        return "updated"


def _percentile(sorted_values: list[int], pct: float) -> int:
    if not sorted_values:
        return 0
    idx = int(round(pct * (len(sorted_values) - 1)))
    return int(sorted_values[max(0, min(idx, len(sorted_values) - 1))])


def get_admin_stats(db_path: Path, days: int = 7) -> AdminStats:
    """Compute aggregate counts, fallback rate, feedback totals, and latency percentiles."""
    cutoff = (datetime.now(UTC) - timedelta(days=days)).isoformat()
    with open_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT status, language_resolved, generation_mode, latency_ms
            FROM query_logs
            WHERE created_at >= ?
            """,
            (cutoff,),
        ).fetchall()

        fb_rows = conn.execute(
            """
            SELECT f.rating, COUNT(*) AS cnt
            FROM feedback f
            JOIN query_logs q ON q.request_id = f.request_id
            WHERE q.created_at >= ?
            GROUP BY f.rating
            """,
            (cutoff,),
        ).fetchall()

    total_requests = len(rows)
    by_status: dict[str, int] = {}
    by_language: dict[str, int] = {}
    latencies: list[int] = []
    ok_or_answered = 0
    extractive_count = 0

    for row in rows:
        status = str(row["status"])
        lang = str(row["language_resolved"])
        mode = str(row["generation_mode"])
        by_status[status] = by_status.get(status, 0) + 1
        by_language[lang] = by_language.get(lang, 0) + 1
        latencies.append(int(row["latency_ms"]))
        if mode in ("llm", "extractive"):
            ok_or_answered += 1
            if mode == "extractive":
                extractive_count += 1

    fb_map = {str(r["rating"]): int(r["cnt"]) for r in fb_rows}
    latencies.sort()
    fallback_rate = round(extractive_count / ok_or_answered, 4) if ok_or_answered else 0.0

    return AdminStats(
        period_days=days,
        total_requests=total_requests,
        by_status=by_status,
        by_language=by_language,
        fallback_rate=fallback_rate,
        feedback=FeedbackCounts(up=fb_map.get("up", 0), down=fb_map.get("down", 0)),
        latency_ms=LatencyPercentiles(
            p50=_percentile(latencies, 0.50),
            p95=_percentile(latencies, 0.95),
        ),
    )


def delete_expired_logs(db_path: Path, retention_days: int = 90) -> int:
    """Delete query_logs rows older than retention_days (feedback cascades)."""
    cutoff = (datetime.now(UTC) - timedelta(days=retention_days)).isoformat()
    with open_connection(db_path) as conn:
        cursor = conn.execute(
            "DELETE FROM query_logs WHERE created_at < ?",
            (cutoff,),
        )
        conn.commit()
        return int(cursor.rowcount or 0)
