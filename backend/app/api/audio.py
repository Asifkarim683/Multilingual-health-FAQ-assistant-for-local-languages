"""Audio synthesis router for GET /api/answers/{request_id}/audio."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Request
from fastapi.responses import Response

from app.core.errors import AppError
from app.core.rate_limit import resolve_client_ip
from app.speech.tts import TTSUnavailableError

router = APIRouter(tags=["Public"])


@router.get("/api/answers/{request_id}/audio")
def get_answer_audio(
    request_id: uuid.UUID,
    request: Request,
    speed: float | None = Query(default=None),
) -> Response:
    """Synthesize MP3 audio only for an existing stored answer id."""
    _ = speed  # Playback speed is handled client-side per openapi.yaml.
    state = request.app.state
    settings = state.settings
    state.rate_limiter.check(
        "default",
        resolve_client_ip(request, settings.trust_proxy),
        settings.default_rate_limit_per_min,
    )

    stored: tuple[str, str] | None = state.answer_text_store.get(str(request_id))
    if stored is None:
        raise AppError(404, "not_found", "Answer audio not found or expired.")

    answer_text, lang_code = stored
    lang_entry = state.language_registry.languages.get(lang_code)
    if not settings.tts_enabled or lang_entry is None or lang_entry.tts is None:
        raise AppError(
            422,
            "unsupported_language",
            f"Text-to-speech is unavailable for language '{lang_code}'.",
        )

    try:
        mp3_bytes = state.synthesizer.synthesize(answer_text, tts_code=lang_entry.tts.code)
    except TTSUnavailableError as exc:
        raise AppError(503, "provider_unavailable", str(exc)) from exc

    return Response(
        content=mp3_bytes,
        media_type="audio/mpeg",
        headers={"Cache-Control": "public, max-age=3600"},
    )
