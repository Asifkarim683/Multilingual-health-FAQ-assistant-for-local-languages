"""Retention cleanup script deleting query_logs older than LOG_RETENTION_DAYS (default 90)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REBUILD_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REBUILD_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.settings import get_settings  # noqa: E402
from app.db.repository import delete_expired_logs  # noqa: E402


def main() -> int:
    settings = get_settings()
    db_path = settings.resolve_path(settings.database_path)
    if not db_path.exists():
        print(json.dumps({"deleted": 0, "reason": "database_not_initialized"}))
        return 0
    deleted = delete_expired_logs(db_path, retention_days=settings.log_retention_days)
    print(json.dumps({"deleted": deleted, "retention_days": settings.log_retention_days}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
