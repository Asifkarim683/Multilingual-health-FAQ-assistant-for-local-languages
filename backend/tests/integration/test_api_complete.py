"""Integration and OpenAPI contract tests for Phase 7 complete backend API."""

from __future__ import annotations

import json
import sqlite3
import uuid
from pathlib import Path

import app.speech.tts as tts_module
import yaml
from app.core.settings import Settings
from app.db.repository import delete_expired_logs
from app.ingestion.build_index import build_index
from app.main import create_app
from fastapi.testclient import TestClient

REBUILD_ROOT = Path(__file__).resolve().parents[3]


def _setup_app(
    tmp_path: Path,
    *,
    ask_limit: int = 20,
    trust_proxy: bool = False,
    admin_key: str = "test-admin-secret",
) -> tuple[Settings, Path]:
    index_dir = tmp_path / "processed"
    db_path = tmp_path / "api_test.db"
    settings = Settings(
        app_env="test",
        database_path=db_path,
        index_dir=index_dir,
        sources_dir=REBUILD_ROOT / "data" / "sources",
        config_dir=REBUILD_ROOT / "config",
        llm_provider="mock",
        embedding_provider="local",
        embedding_model="char-wb-tfidf-3-5",
        confidence_threshold=0.22,
        ask_rate_limit_per_min=ask_limit,
        trust_proxy=trust_proxy,
        admin_api_key=admin_key,
    )
    build_index(settings=settings, include_experimental=False)
    return (settings, db_path)


def test_ask_pipeline_cache_privacy_and_feedback(tmp_path: Path) -> None:
    settings, db_path = _setup_app(tmp_path)
    app = create_app(settings)

    with TestClient(app) as client:
        # Security headers + SPA root served cleanly when frontend/dist exists
        root_resp = client.get("/")
        assert root_resp.status_code in (200, 404)
        assert root_resp.headers["X-Content-Type-Options"] == "nosniff"
        assert root_resp.headers["X-Frame-Options"] == "DENY"
        assert root_resp.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert "default-src 'self'" in root_resp.headers["Content-Security-Policy"]

        # 1. Valid health question with typo -> ok + corrected_query
        resp1 = client.post(
            "/api/ask",
            json={"question": "What are symptoms of diarheaa?", "language": "en"},
        )
        assert resp1.status_code == 200
        body1 = resp1.json()
        assert body1["status"] == "ok"
        assert body1["generation_mode"] == "llm"
        assert body1["language"] == "en"
        assert body1["corrected_query"] is not None
        assert len(body1["citations"]) >= 1
        req_id_1 = body1["request_id"]
        uuid.UUID(req_id_1)

        # 2. Repeat identical normalized question -> hits answer cache
        resp2 = client.post(
            "/api/ask",
            json={"question": "What are symptoms of diarheaa?", "language": "en"},
        )
        assert resp2.status_code == 200
        assert resp2.json()["request_id"] != req_id_1

        # 3. Emergency -> fixed localized template with 112/108, never cached
        resp_emg = client.post(
            "/api/ask",
            json={"question": "severe chest pain and sweating", "language": "en"},
        )
        assert resp_emg.status_code == 200
        emg = resp_emg.json()
        assert emg["status"] == "emergency"
        assert emg["generation_mode"] == "none"
        assert emg["emergency_numbers"] == ["112", "108"]

        # 4. Out-of-scope -> fixed refusal
        resp_oos = client.post(
            "/api/ask",
            json={"question": "best biryani recipe with chicken", "language": "en"},
        )
        assert resp_oos.status_code == 200
        assert resp_oos.json()["status"] == "out_of_scope"
        assert resp_oos.json()["generation_mode"] == "none"

        # 5. Feedback: unknown -> 404; first -> stored; second -> updated
        unknown_fb = client.post(
            "/api/feedback",
            json={"request_id": str(uuid.uuid4()), "rating": "up"},
        )
        assert unknown_fb.status_code == 404

        fb1 = client.post("/api/feedback", json={"request_id": req_id_1, "rating": "up"})
        assert fb1.status_code == 200
        assert fb1.json() == {"status": "stored"}

        fb2 = client.post(
            "/api/feedback",
            json={"request_id": req_id_1, "rating": "down", "reason": "wrong"},
        )
        assert fb2.status_code == 200
        assert fb2.json() == {"status": "updated"}

    # Inspect SQLite privacy & cache flags directly (A-06, A-09)
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute("SELECT * FROM query_logs").fetchall()
        assert len(rows) == 4
        dumped = json.dumps(rows)
        assert "biryani" not in dumped
        assert "sweating" not in dumped
        assert "127.0.0.1" not in dumped
        cache_hits = [r[10] for r in rows]
        assert 1 in cache_hits

        fb_count = conn.execute("SELECT COUNT(*) FROM feedback").fetchone()[0]
        assert fb_count == 1

    # Retention cleanup smoke check
    assert delete_expired_logs(db_path, retention_days=90) == 0


def test_audio_sources_and_admin_endpoints(tmp_path: Path, monkeypatch) -> None:
    settings, _ = _setup_app(tmp_path, admin_key="super-secret-key")
    app = create_app(settings)

    synth_calls = 0

    def fake_gtts(clean_text: str, tts_code: str) -> bytes:
        nonlocal synth_calls
        synth_calls += 1
        return f"MP3:{tts_code}:{len(clean_text)}".encode("utf-8")

    def fake_gemini_tts(
        clean_text: str,
        tts_code: str,
        **_kwargs,
    ) -> tuple[bytes, str]:
        nonlocal synth_calls
        synth_calls += 1
        return (f"WAV:{tts_code}:{len(clean_text)}".encode("utf-8"), "audio/wav")

    monkeypatch.setattr(tts_module, "_gtts_synthesize_bytes", fake_gtts)
    monkeypatch.setattr(tts_module, "_gemini_synthesize_wav_bytes", fake_gemini_tts)

    with TestClient(app) as client:
        # Unknown request id audio -> 404
        assert client.get(f"/api/answers/{uuid.uuid4()}/audio").status_code == 404

        # Valid EN answer -> 200 audio/mpeg + cache reuse
        ask_en = client.post(
            "/api/ask",
            json={"question": "What are early symptoms of dengue?", "language": "en"},
        ).json()
        req_en = ask_en["request_id"]

        a1 = client.get(f"/api/answers/{req_en}/audio")
        assert a1.status_code == 200
        assert a1.headers["content-type"].startswith("audio/mpeg")
        assert a1.headers["cache-control"] == "public, max-age=3600"

        a2 = client.get(f"/api/answers/{req_en}/audio")
        assert a2.status_code == 200
        assert synth_calls == 1

        # Odia uses Gemini TTS -> 200 audio/wav + cache reuse
        ask_or = client.post(
            "/api/ask",
            json={"question": "ଡେଙ୍ଗୁ ଜ୍ୱରର ପ୍ରମୁଖ ଲକ୍ଷଣଗୁଡ଼ିକ କ'ଣ?", "language": "or"},
        ).json()
        assert ask_or["status"] == "ok"
        a_or = client.get(f"/api/answers/{ask_or['request_id']}/audio")
        assert a_or.status_code == 200
        assert a_or.headers["content-type"].startswith("audio/wav")
        assert synth_calls == 2

        # Sources list and filter
        all_sources = client.get("/api/sources")
        assert all_sources.status_code == 200
        assert len(all_sources.json()) == 55
        en_sources = client.get("/api/sources", params={"language": "en"})
        assert en_sources.status_code == 200
        assert len(en_sources.json()) == 15
        assert all(item["language"] == "en" for item in en_sources.json())

        # Admin auth checks (AC-01, AC-02, AC-03, AC-05)
        assert client.get("/api/admin/stats").status_code == 401
        assert (
            client.get("/api/admin/stats", headers={"X-Admin-Key": "wrong"}).status_code
            == 401
        )
        stats_resp = client.get(
            "/api/admin/stats",
            headers={"X-Admin-Key": "super-secret-key"},
        )
        assert stats_resp.status_code == 200
        stats = stats_resp.json()
        assert stats["total_requests"] == 2
        assert req_en not in json.dumps(stats)

    # Admin unset -> 404 (AC-04)
    no_admin_settings, _ = _setup_app(tmp_path / "no_admin", admin_key="")
    with TestClient(create_app(no_admin_settings)) as client_no_admin:
        assert client_no_admin.get("/api/admin/stats").status_code == 404


def test_rate_limiter_proxy_and_malformed_inputs(tmp_path: Path) -> None:
    settings, _ = _setup_app(tmp_path, ask_limit=2, trust_proxy=True)
    app = create_app(settings)

    with TestClient(app) as client:
        # Malformed length & language checks (M-01, M-02, M-03, M-07, M-09, M-10)
        assert client.post("/api/ask", json={"question": ""}).status_code == 422
        assert client.post("/api/ask", json={"question": "a"}).status_code == 422
        assert client.post("/api/ask", json={"question": "x" * 1001}).status_code == 422
        assert (
            client.post("/api/ask", json={"question": "dengue", "language": "zz"}).status_code
            == 422
        )
        # M-09 mixed Latin + Devanagari script question handled cleanly without crash
        mixed = client.post(
            "/api/ask",
            json={"question": "मेरे dengue fever बुखार लक्षण", "language": "auto"},
        )
        assert mixed.status_code == 200

        # Two requests from IP 10.0.0.1 succeed, 3rd returns 429 with Retry-After
        h1 = {"X-Forwarded-For": "10.0.0.1"}
        assert client.post("/api/ask", json={"question": "ab"}, headers=h1).status_code == 200
        assert (
            client.post(
                "/api/ask",
                json={"question": "dengue\x00 '; DROP TABLE query_logs; --"},
                headers=h1,
            ).status_code
            == 200
        )
        limited = client.post(
            "/api/ask",
            json={"question": "<script>alert(1)</script> fever"},
            headers=h1,
        )
        assert limited.status_code == 429
        assert int(limited.headers["Retry-After"]) >= 1

        # Different client IP behind proxy stays unaffected
        h2 = {"X-Forwarded-For": "10.0.0.2"}
        assert client.post("/api/ask", json={"question": "x" * 1000}, headers=h2).status_code == 200


def test_openapi_runtime_matches_documented_spec(tmp_path: Path) -> None:
    settings, _ = _setup_app(tmp_path)
    app = create_app(settings)
    generated = app.openapi()
    spec = yaml.safe_load((REBUILD_ROOT / "docs" / "openapi.yaml").read_text(encoding="utf-8"))

    # Every documented path & HTTP method must exist cleanly in runtime FastAPI OpenAPI schema.
    for path, path_item in spec["paths"].items():
        assert path in generated["paths"], f"Missing OpenAPI path: {path}"
        for method in path_item:
            assert method in generated["paths"][path], f"Missing {method.upper()} {path}"

    # Verify core component schemas exist with matching required keys.
    gen_schemas = generated["components"]["schemas"]
    for name in (
        "HealthResponse",
        "LanguageInfo",
        "AskRequest",
        "AskResponse",
        "Citation",
        "FeedbackRequest",
        "FeedbackResponse",
        "SourceInfo",
        "AdminStats",
    ):
        assert name in gen_schemas, f"Missing schema component: {name}"
        spec_props = set(spec["components"]["schemas"][name]["properties"].keys())
        gen_props = set(gen_schemas[name]["properties"].keys())
        assert spec_props == gen_props, f"Property mismatch in {name}: {spec_props ^ gen_props}"
