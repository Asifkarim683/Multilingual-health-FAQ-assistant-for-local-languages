"""Language metadata router for GET /api/languages."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.api.schemas import LanguageCode, LanguageInfo, QuickTopic
from app.core.rate_limit import resolve_client_ip

router = APIRouter(tags=["Public"])


@router.get("/api/languages", response_model=list[LanguageInfo])
def get_languages(request: Request) -> list[LanguageInfo]:
    """Return validated language registry entries and UI strings."""
    state = request.app.state
    settings = state.settings
    if hasattr(state, "rate_limiter"):
        state.rate_limiter.check(
            "default",
            resolve_client_ip(request, settings.trust_proxy),
            settings.default_rate_limit_per_min,
        )
    registry = state.language_registry
    items: list[LanguageInfo] = []
    for code, entry in registry.languages.items():
        lang_code: LanguageCode = code  # type: ignore[assignment]
        items.append(
            LanguageInfo(
                code=lang_code,
                name=entry.name,
                native_name=entry.native_name,
                script=entry.script,
                font=entry.font,
                status=entry.status,
                speech_recognition_locale=entry.speech_recognition_locale,
                tts_available=settings.tts_enabled and entry.tts is not None,
                example_questions=list(entry.example_questions),
                quick_topics=[
                    QuickTopic(label=qt.label, question=qt.question)
                    for qt in entry.quick_topics
                ],
                ui_strings=dict(entry.ui_strings),
                disclaimer=entry.disclaimer,
            )
        )
    return items
