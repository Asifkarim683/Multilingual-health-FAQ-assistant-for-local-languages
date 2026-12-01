"""SQLite WAL connection helper and numbered SQL migration runner."""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
MIGRATION_FILENAME_RE = re.compile(r"^(\d+)_.*\.sql$")


def get_connection(db_path: Path) -> sqlite3.Connection:
    """Open SQLite connection with WAL journal mode and foreign keys enabled."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def open_connection(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Yield a WAL SQLite connection and deterministically close it on exit."""
    conn = get_connection(db_path)
    try:
        yield conn
    finally:
        conn.close()


def _parse_migration_version(file_path: Path) -> int:
    match = MIGRATION_FILENAME_RE.match(file_path.name)
    if not match:
        raise ValueError(f"Invalid migration filename (expected NNN_name.sql): {file_path.name}")
    return int(match.group(1))


def run_migrations(db_path: Path, migrations_dir: Path = MIGRATIONS_DIR) -> list[int]:
    """Apply pending numbered SQL migrations in order and return newly applied versions."""
    if not migrations_dir.exists():
        raise FileNotFoundError(f"Migrations directory not found: {migrations_dir}")

    sql_files = sorted(migrations_dir.glob("*.sql"), key=_parse_migration_version)
    applied_now: list[int] = []

    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                applied_at TEXT NOT NULL
            )
            """
        )
        rows = conn.execute("SELECT version FROM schema_migrations").fetchall()
        applied_versions = {int(row["version"]) for row in rows}

        for sql_file in sql_files:
            version = _parse_migration_version(sql_file)
            if version in applied_versions:
                continue
            sql_script = sql_file.read_text(encoding="utf-8")
            conn.executescript(sql_script)
            conn.execute("PRAGMA foreign_keys=ON;")
            now_utc = datetime.now(UTC).isoformat()
            conn.execute(
                "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                (version, now_utc),
            )
            conn.commit()
            applied_now.append(version)

    return applied_now
