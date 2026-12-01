"""Feedback submission router for POST /api/feedback."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.api.schemas import FeedbackRequest, FeedbackResponse
from app.core.errors import AppError
from app.core.rate_limit import resolve_client_ip
from app.db.repository import upsert_feedback

router = APIRouter(tags=["Public"])


@router.post("/api/feedback", response_model=FeedbackResponse)
def submit_feedback(payload: FeedbackRequest, request: Request) -> FeedbackResponse:
    """Create or update single feedback entry tied to an existing request_id."""
    state = request.app.state
    settings = state.settings
    state.rate_limiter.check(
        "default",
        resolve_client_ip(request, settings.trust_proxy),
        settings.default_rate_limit_per_min,
    )

    db_path = settings.resolve_path(settings.database_path)
    result = upsert_feedback(
        db_path,
        request_id=str(payload.request_id),
        rating=payload.rating,
        reason=payload.reason,
    )
    if result is None:
        raise AppError(404, "not_found", f"Unknown request_id: {payload.request_id}")

    return FeedbackResponse(status=result)  # type: ignore[arg-type]
