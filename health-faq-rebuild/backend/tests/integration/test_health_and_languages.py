"""Integration tests for FastAPI skeleton, /api/health, /api/languages, and error envelope."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from app.core.languages import LanguageConfigError
from app.core.settings import Settings
from app.ingestion.build_index import IndexIntegrityError
from app.ingestion.manifest import compute_file_sha256
from app.main import create_app
from fastapi.testclient import TestClient

REBUILD_ROOT = Path(__file__).resolve().parents[3]


def _make_settings(tmp_path: Path, with_index: bool = False) -> Settings:
    index_dir = tmp_path / "processed"
    index_dir.mkdir(parents=True, exist_ok=True)
    if with_index:
        chunks_path = index_dir / "chunks.jsonl"
        chunks_path.write_text('{"chunk_id": "c1"}\n', encoding="utf-8")
        np.save(index_dir / "embeddings.npy", np.zeros((1, 4), dtype=np.float32))
        (index_dir / "index_meta.json").write_text(
            json.dumps(
                {
                    "kb_version": "2026-12-01.1",
                    "built_at": "2026-12-01T00:00:00Z",
                    "embedding_provider": "local",
                    "embedding_model": "char-wb-tfidf-3-5",
                    "embedding_dim": 4,
                    "document_count": 1,
                    "chunk_count": 1,
                    "chunk_size_tokens": 250,
                    "chunk_overlap_tokens": 50,
                    "chunks_sha256": compute_file_sha256(chunks_path),
                }
            ),
            encoding="utf-8",
        )
    return Settings(
        app_env="test",
        database_path=tmp_path / "test.db",
        index_dir=index_dir,
        config_dir=REBUILD_ROOT / "config",
        llm_provider="mock",
    )


def test_health_degraded_without_index_and_ok_with_index(tmp_path: Path) -> None:
    app_degraded = create_app(_make_settings(tmp_path / "no_idx", with_index=False))
    with TestClient(app_degraded) as client:
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert "X-Request-ID" in resp.headers
        data = resp.json()
        assert data["status"] == "degraded"
        assert data["knowledge_base_version"] == "unbuilt"
        assert data["total_chunks"] == 0
        assert data["supported_languages"] == ["en", "hi", "or", "bn", "te", "ta"]
        assert data["llm_configured"] is False

    app_ok = create_app(_make_settings(tmp_path / "with_idx", with_index=True))
    with TestClient(app_ok) as client:
        resp = client.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["knowledge_base_version"] == "2026-12-01.1"
        assert data["total_chunks"] == 1


def test_app_refuses_to_start_when_embeddings_mismatch_chunks(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path / "corrupt", with_index=True)
    np.save(settings.index_dir / "embeddings.npy", np.zeros((3, 4), dtype=np.float32))
    app = create_app(settings)
    with pytest.raises(IndexIntegrityError):
        with TestClient(app):
            pass


def test_languages_endpoint_contract(tmp_path: Path) -> None:
    app = create_app(_make_settings(tmp_path))
    with TestClient(app) as client:
        resp = client.get("/api/languages")
        assert resp.status_code == 200
        items = resp.json()
        assert len(items) == 6
        by_code = {item["code"]: item for item in items}
        assert by_code["en"]["status"] == "stable"
        assert by_code["en"]["tts_available"] is True
        assert by_code["or"]["tts_available"] is False
        assert by_code["hi"]["status"] == "experimental"
        assert len(by_code["hi"]["example_questions"]) == 4
        assert len(by_code["hi"]["quick_topics"]) == 5


def test_not_found_returns_standard_error_envelope(tmp_path: Path) -> None:
    app = create_app(_make_settings(tmp_path))
    with TestClient(app) as client:
        resp = client.get("/api/nonexistent", headers={"X-Request-ID": "trace-999"})
        assert resp.status_code == 404
        assert resp.headers["X-Request-ID"] == "trace-999"
        body = resp.json()
        assert body["error"]["code"] == "not_found"
        assert body["error"]["request_id"] == "trace-999"


def test_app_fails_fast_on_missing_config(tmp_path: Path) -> None:
    bad_settings = Settings(
        app_env="test",
        database_path=tmp_path / "test.db",
        config_dir=tmp_path / "missing_cfg",
    )
    app = create_app(bad_settings)
    with pytest.raises(LanguageConfigError):
        with TestClient(app):
            pass
