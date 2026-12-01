"""Isolated text-to-speech wrapper around gTTS with markdown cleanup and MP3 caching."""

from __future__ import annotations

import hashlib
import re
from io import BytesIO

from app.core.cache import BoundedTTLCache

CITATION_BRACKET_RE = re.compile(r"\s*\[\d+\]")
MARKDOWN_SYMBOL_RE = re.compile(r"(^#+\s*|[*_`~])", re.MULTILINE)


class TTSUnavailableError(RuntimeError):
    """Raised when the external TTS provider fails or cannot produce MP3 bytes."""


def clean_text_for_speech(text: str, max_chars: int = 800) -> str:
    """Strip inline citations and markdown tokens before synthesizing speech."""
    no_citations = CITATION_BRACKET_RE.sub("", text or "")
    no_md = MARKDOWN_SYMBOL_RE.sub("", no_citations)
    normalized = " ".join(no_md.split()).strip()
    if len(normalized) > max_chars:
        return normalized[:max_chars].rsplit(" ", 1)[0].strip()
    return normalized


def _gtts_synthesize_bytes(clean_text: str, tts_code: str) -> bytes:
    try:
        from gtts import gTTS
    except ImportError as exc:
        raise TTSUnavailableError("gTTS library is not installed.") from exc

    buf = BytesIO()
    try:
        tts = gTTS(text=clean_text, lang=tts_code)
        tts.write_to_fp(buf)
        data = buf.getvalue()
    except Exception as exc:  # noqa: BLE001
        raise TTSUnavailableError(f"gTTS synthesis failed: {exc}") from exc

    if not data:
        raise TTSUnavailableError("gTTS returned empty audio payload.")
    return data


class SpeechSynthesizer:
    """Synthesizes and caches MP3 audio bytes for verified TTS languages."""

    def __init__(self, max_chars: int = 800, cache_size: int = 200) -> None:
        self._max_chars = max_chars
        self._cache: BoundedTTLCache[bytes] = BoundedTTLCache(
            max_size=cache_size,
            ttl_seconds=3600,
        )

    def synthesize(self, text: str, tts_code: str) -> bytes:
        """Convert stored answer text into MP3 bytes, using bounded cache."""
        clean_text = clean_text_for_speech(text, max_chars=self._max_chars)
        if not clean_text:
            raise TTSUnavailableError("No speakable text after cleanup.")

        key = hashlib.sha256(f"{tts_code}|{clean_text}".encode("utf-8")).hexdigest()
        cached = self._cache.get(key)
        if cached is not None:
            return cached

        audio_bytes = _gtts_synthesize_bytes(clean_text, tts_code)
        self._cache.set(key, audio_bytes)
        return audio_bytes
