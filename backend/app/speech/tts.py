"""Isolated text-to-speech wrappers (gTTS MP3 + Gemini TTS WAV) with cleanup and caching."""

from __future__ import annotations

import base64
import hashlib
import re
from io import BytesIO
from threading import Lock
from typing import Any

import httpx

from app.core.cache import BoundedTTLCache

CITATION_BRACKET_RE = re.compile(r"\s*\[\d+\]")
MARKDOWN_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
MARKDOWN_SYMBOL_RE = re.compile(r"(^#+\s*|^\s*[-*]\s+|[*_`~])", re.MULTILINE)


class TTSUnavailableError(RuntimeError):
    """Raised when the external TTS provider fails or cannot produce MP3 bytes."""


def clean_text_for_speech(text: str, max_chars: int = 800) -> str:
    """Strip inline citations, markdown links, and formatting tokens before speech synthesis."""
    no_citations = CITATION_BRACKET_RE.sub("", text or "")
    no_links = MARKDOWN_LINK_RE.sub(r"\1", no_citations)
    no_md = MARKDOWN_SYMBOL_RE.sub("", no_links)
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


def _gemini_synthesize_wav_bytes(
    clean_text: str,
    tts_code: str,
    *,
    api_key: str,
    model: str,
    voice_name: str = "Kore",
    timeout_seconds: int = 25,
) -> tuple[bytes, str]:
    _ = tts_code
    key = api_key.strip()
    model_id = model.strip()
    if not key or not model_id:
        raise TTSUnavailableError("Gemini TTS credentials or model are not configured.")

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent"
    body: dict[str, Any] = {
        "contents": [{"parts": [{"text": clean_text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {
                        "voiceName": voice_name,
                    }
                }
            },
        },
    }
    try:
        resp = httpx.post(
            url,
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
            json=body,
            timeout=timeout_seconds,
        )
    except httpx.HTTPError as exc:
        raise TTSUnavailableError(f"Gemini TTS network error: {exc.__class__.__name__}") from exc

    if resp.status_code != 200:
        raise TTSUnavailableError(f"Gemini TTS returned HTTP {resp.status_code}")

    payload = resp.json()
    for candidate in payload.get("candidates") or []:
        parts = (candidate.get("content") or {}).get("parts") or []
        for part in parts:
            inline = part.get("inlineData") or part.get("inline_data") or {}
            b64_data = inline.get("data")
            if b64_data:
                try:
                    raw = base64.b64decode(b64_data)
                except ValueError as exc:
                    raise TTSUnavailableError("Gemini TTS returned invalid base64 audio.") from exc
                if not raw:
                    continue
                mime_type = str(inline.get("mimeType") or inline.get("mime_type") or "audio/wav")
                return (raw, mime_type)

    raise TTSUnavailableError("Gemini TTS returned empty audio payload.")


class SpeechSynthesizer:
    """Synthesizes and caches audio bytes for verified TTS providers and languages."""

    def __init__(
        self,
        max_chars: int = 800,
        cache_size: int = 200,
        gemini_api_key: str = "",
        gemini_model: str = "",
        gemini_voice: str = "Kore",
        timeout_seconds: int = 25,
    ) -> None:
        self._max_chars = max_chars
        self._gemini_api_key = gemini_api_key
        self._gemini_model = gemini_model
        self._gemini_voice = gemini_voice
        self._timeout_seconds = timeout_seconds
        self._cache: BoundedTTLCache[tuple[bytes, str]] = BoundedTTLCache(
            max_size=cache_size,
            ttl_seconds=3600,
        )
        self._locks_guard = Lock()
        self._key_locks: dict[str, Lock] = {}

    def _get_key_lock(self, key: str) -> Lock:
        with self._locks_guard:
            lock = self._key_locks.get(key)
            if lock is None:
                if len(self._key_locks) > 512:
                    self._key_locks.clear()
                lock = Lock()
                self._key_locks[key] = lock
            return lock

    def synthesize_audio(
        self,
        text: str,
        tts_code: str,
        provider: str = "gtts",
    ) -> tuple[bytes, str]:
        """Convert stored answer text into (audio_bytes, media_type) using bounded cache."""
        clean_text = clean_text_for_speech(text, max_chars=self._max_chars)
        if not clean_text:
            raise TTSUnavailableError("No speakable text after cleanup.")

        provider_norm = provider.strip().lower() or "gtts"
        key = hashlib.sha256(
            f"{provider_norm}|{tts_code}|{clean_text}".encode("utf-8")
        ).hexdigest()
        cached = self._cache.get(key)
        if cached is not None:
            return cached

        with self._get_key_lock(key):
            cached = self._cache.get(key)
            if cached is not None:
                return cached
            if provider_norm == "gemini":
                audio_payload = _gemini_synthesize_wav_bytes(
                    clean_text,
                    tts_code,
                    api_key=self._gemini_api_key,
                    model=self._gemini_model,
                    voice_name=self._gemini_voice,
                    timeout_seconds=self._timeout_seconds,
                )
            elif provider_norm == "gtts":
                audio_payload = (_gtts_synthesize_bytes(clean_text, tts_code), "audio/mpeg")
            else:
                raise TTSUnavailableError(f"Unsupported TTS provider: {provider_norm}")
            self._cache.set(key, audio_payload)
            return audio_payload

    def synthesize(self, text: str, tts_code: str, provider: str = "gtts") -> bytes:
        """Convert stored answer text into audio bytes."""
        return self.synthesize_audio(text, tts_code=tts_code, provider=provider)[0]
