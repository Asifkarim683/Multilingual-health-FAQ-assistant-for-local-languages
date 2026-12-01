"""Unit tests for TTS cleanup, caching isolation, and concurrent synthesis coalescing."""

from __future__ import annotations

import threading
import time
import uuid

import app.speech.tts as tts_module
from app.core.settings import Settings
from app.ingestion.build_index import build_index
from app.main import create_app
from app.speech.tts import SpeechSynthesizer, clean_text_for_speech
from fastapi.testclient import TestClient


def test_clean_text_for_speech_strips_citations_links_and_bullets() -> None:
    raw = "## Key Points\n- Drink **safe** [ORS](https://who.int/ors) fluids [1].\n- Rest well [2]."
    cleaned = clean_text_for_speech(raw)
    assert "[1]" not in cleaned
    assert "[2]" not in cleaned
    assert "https://who.int/ors" not in cleaned
    assert cleaned == "Key Points Drink safe ORS fluids. Rest well."


def test_speech_synthesizer_isolates_cache_by_language_and_coalesces_concurrent(
    monkeypatch,
) -> None:
    calls: list[tuple[str, str]] = []
    calls_lock = threading.Lock()

    def slow_fake_gtts(clean_text: str, tts_code: str) -> bytes:
        time.sleep(0.05)
        with calls_lock:
            calls.append((tts_code, clean_text))
        return f"{tts_code}:{clean_text}".encode("utf-8")

    monkeypatch.setattr(tts_module, "_gtts_synthesize_bytes", slow_fake_gtts)

    synth = SpeechSynthesizer()
    results: list[bytes] = []

    def worker(code: str) -> None:
        results.append(synth.synthesize("Same text [1].", tts_code=code))

    t1 = threading.Thread(target=worker, args=("en",))
    t2 = threading.Thread(target=worker, args=("en",))
    t3 = threading.Thread(target=worker, args=("hi",))
    t1.start()
    t2.start()
    t3.start()
    t1.join()
    t2.join()
    t3.join()

    # Identical (en, text) concurrent calls synthesize once; distinct language hi stays isolated.
    assert sorted(c[0] for c in calls) == ["en", "hi"]
    assert b"en:Same text." in results
    assert b"hi:Same text." in results


def test_audio_endpoint_rejects_script_mismatched_extractive_answer(tmp_path, monkeypatch) -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    index_dir = tmp_path / "processed"
    settings = Settings(
        app_env="test",
        database_path=tmp_path / "tts_test.db",
        index_dir=index_dir,
        sources_dir=root / "data" / "sources",
        config_dir=root / "config",
        llm_provider="mock",
        embedding_provider="local",
        embedding_model="char-wb-tfidf-3-5",
        confidence_threshold=0.22,
    )
    build_index(settings=settings, include_experimental=False)
    app = create_app(settings)

    def fail_if_called(clean_text: str, tts_code: str) -> bytes:
        raise AssertionError(f"TTS should not run for mismatched script: {tts_code}")

    monkeypatch.setattr(tts_module, "_gtts_synthesize_bytes", fail_if_called)

    with TestClient(app) as client:
        req_id = str(uuid.uuid4())
        # Inject a mismatched entry (English text tagged as Hindi) into answer_text_store
        app.state.answer_text_store.set(req_id, ("Untranslated English fallback.", "hi"))
        resp = client.get(f"/api/answers/{req_id}/audio")
        assert resp.status_code == 422
        assert resp.json()["error"]["code"] == "unsupported_language"


def test_gemini_tts_synthesizes_odia_wav_and_isolates_provider_cache(monkeypatch) -> None:
    import base64

    captured: list[dict] = []

    class FakeResp:
        status_code = 200

        def json(self) -> dict:
            encoded = base64.b64encode(b"RIFFmockwavdata").decode("ascii")
            return {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"inlineData": {"mimeType": "audio/wav", "data": encoded}}
                            ]
                        }
                    }
                ]
            }

    def fake_post(url: str, headers: dict, json: dict, timeout: int):
        captured.append({"url": url, "headers": headers, "json": json, "timeout": timeout})
        return FakeResp()

    monkeypatch.setattr(tts_module.httpx, "post", fake_post)

    synth = SpeechSynthesizer(
        gemini_api_key="test-key",
        gemini_model="gemini-3.8-flash-lite-tts",
        gemini_voice="Kore",
    )
    wav_bytes, mime = synth.synthesize_audio(
        "ଡେଙ୍ଗୁ ଜ୍ୱରର ଲକ୍ଷଣ [1]।",
        tts_code="or",
        provider="gemini",
    )
    assert wav_bytes == b"RIFFmockwavdata"
    assert mime == "audio/wav"
    assert len(captured) == 1
    assert "gemini-3.8-flash-lite-tts:generateContent" in captured[0]["url"]

    # Second identical call hits bounded cache without calling Gemini again.
    wav_cached, mime_cached = synth.synthesize_audio(
        "ଡେଙ୍ଗୁ ଜ୍ୱରର ଲକ୍ଷଣ [1]।",
        tts_code="or",
        provider="gemini",
    )
    assert wav_cached == b"RIFFmockwavdata"
    assert mime_cached == "audio/wav"
    assert len(captured) == 1
