"""Online SQLite database backup script (safe while the API server runs)."""

from __future__ import annotations

import json
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

REBUILD_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REBUILD_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.settings import get_settings  # noqa: E402


def backup_sqlite_db(src_db: Path, backup_dir: Path) -> Path:
    """Create timestamped online backup using SQLite backup API and verify integrity."""
    if not src_db.exists():
        raise FileNotFoundError(f"Source database does not exist: {src_db}")

    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    dest_db = backup_dir / f"health_assistant-{stamp}.db"

    with closing(sqlite3.connect(src_db)) as src_conn:
        with closing(sqlite3.connect(dest_db)) as dst_conn:
            src_conn.backup(dst_conn)

    with closing(sqlite3.connect(dest_db)) as check_conn:
        row = check_conn.execute("PRAGMA integrity_check;").fetchone()
        if not row or row[0] != "ok":
            raise RuntimeError(f"Backup integrity check failed: {row}")

    return dest_db


def main() -> int:
    settings = get_settings()
    src_db = settings.resolve_path(settings.database_path)
    backup_dir = REBUILD_ROOT / "backups"
    dest = backup_sqlite_db(src_db, backup_dir)
    print(
        json.dumps(
            {
                "status": "ok",
                "source": str(src_db),
                "backup": str(dest),
                "bytes": dest.stat().st_size,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
