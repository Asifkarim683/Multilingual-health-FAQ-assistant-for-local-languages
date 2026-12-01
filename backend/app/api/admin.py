"""Admin aggregate analytics router for GET /api/admin/stats."""

from __future__ import annotations

import hmac

from fastapi import APIRouter, Header, Query, Request

from app.api.schemas import AdminStats
from app.core.errors import AppError
from app.core.rate_limit import resolve_client_ip
from app.db.repository import get_admin_stats

router = APIRouter(tags=["Admin"])


@router.get("/api/admin/stats", response_model=AdminStats)
def read_admin_stats(
    request: Request,
    days: int = Query(default=7, ge=1, le=90),
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> AdminStats:
    """Return aggregate usage counts and percentiles only (constant-time X-Admin-Key auth)."""
    state = request.app.state
    settings = state.settings
    if hasattr(state, "rate_limiter"):
        state.rate_limiter.check(
            "admin",
            resolve_client_ip(request, settings.trust_proxy),
            min(settings.default_rate_limit_per_min, 30),
        )

    configured_key = settings.admin_api_key.strip()
    if not configured_key:
        raise AppError(404, "not_found", "Admin endpoints are not configured.")

    if not x_admin_key or not hmac.compare_digest(x_admin_key, configured_key):
        raise AppError(401, "unauthorized", "Missing or invalid admin API key.")

    db_path = settings.resolve_path(settings.database_path)
    return get_admin_stats(db_path, days=days)
