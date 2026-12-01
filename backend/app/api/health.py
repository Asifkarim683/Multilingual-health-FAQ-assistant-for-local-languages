"""Health check router for GET /api/health."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.api.schemas import HealthResponse, LanguageCode
from app.core.rate_limit import resolve_client_ip

router = APIRouter(tags=["Public"])


@router.get("/api/health", response_model=HealthResponse)
def get_health(request: Request) -> HealthResponse:
    """Return service health, knowledge base readiness, and supported languages."""
    state = request.app.state
    settings = state.settings
    if hasattr(state, "rate_limiter"):
        state.rate_limiter.check(
            "default",
            resolve_client_ip(request, settings.trust_proxy),
            settings.default_rate_limit_per_min,
        )
    registry = state.language_registry
    kb_version: str = state.kb_version
    total_chunks: int = state.total_chunks

    status_value = "ok" if total_chunks > 0 else "degraded"
    supported: list[LanguageCode] = list(registry.languages.keys())  # type: ignore[assignment]

    return HealthResponse(
        status=status_value,
        version=settings.app_version,
        knowledge_base_version=kb_version,
        total_chunks=total_chunks,
        supported_languages=supported,
        llm_configured=settings.llm_configured,
    )
