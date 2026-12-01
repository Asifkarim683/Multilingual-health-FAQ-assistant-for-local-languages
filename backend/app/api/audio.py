"""Audio synthesis router for GET /api/answers/{request_id}/audio."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Request
from fastapi.responses import Response

from app.core.errors import AppError
from app.core.languages import detect_script_language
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

    detected_script = detect_script_language(answer_text)
    if detected_script != lang_code:
        raise AppError(
            422,
            "unsupported_language",
            f"Answer text language '{detected_script}' does not match '{lang_code}' TTS.",
        )

    try:
        audio_bytes, media_type = state.synthesizer.synthesize_audio(
            answer_text,
            tts_code=lang_entry.tts.code,
            provider=lang_entry.tts.provider,
        )
    except TTSUnavailableError as exc:
        raise AppError(503, "provider_unavailable", str(exc)) from exc

    return Response(
        content=audio_bytes,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=3600"},
    )
