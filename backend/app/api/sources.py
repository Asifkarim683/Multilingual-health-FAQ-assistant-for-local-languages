"""Knowledge base provenance router for GET /api/sources."""

from __future__ import annotations

from fastapi import APIRouter, Query, Request

from app.api.schemas import LanguageCode, SourceInfo
from app.core.rate_limit import resolve_client_ip
from app.ingestion.manifest import ManifestEntry

router = APIRouter(tags=["Public"])


@router.get("/api/sources", response_model=list[SourceInfo])
def get_sources(
    request: Request,
    language: LanguageCode | None = Query(default=None),
) -> list[SourceInfo]:
    """Return curated document provenance entries, optionally filtered by language."""
    state = request.app.state
    settings = state.settings
    state.rate_limiter.check(
        "default",
        resolve_client_ip(request, settings.trust_proxy),
        settings.default_rate_limit_per_min,
    )

    manifest_map: dict[str, ManifestEntry] = state.manifest_map
    entries = list(manifest_map.values())
    if language is not None:
        entries = [item for item in entries if item.language == language]

    return [
        SourceInfo(
            source_id=item.source_id,
            title=item.title,
            authority=item.authority,
            language=item.language,
            url=item.url,
            retrieved_at=item.retrieved_at,
            review_status=item.review_status,
        )
        for item in entries
    ]
