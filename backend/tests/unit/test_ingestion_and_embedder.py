"""Unit tests for embedders, index builder, and startup integrity verification."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx
import numpy as np
import pytest
import yaml
from app.core.settings import Settings
from app.ingestion.build_index import (
    IndexIntegrityError,
    build_index,
    verify_index_integrity,
)
from app.ingestion.manifest import compute_file_sha256
from app.retrieval.embedder import (
    EmbeddingError,
    HostedGeminiEmbedder,
    LocalTfidfEmbedder,
    create_embedder,
)


def _seed_manifest(tmp_path: Path) -> Path:
    sources_dir = tmp_path / "sources"
    entries = []
    specs = [
        (
            "who-dengue-en-001",
            "en",
            "vector_borne",
            "original",
            "pending",
            "Dengue fever is spread by mosquitoes. Avoid standing water.",
        ),
        (
            "who-dengue-hi-001",
            "hi",
            "vector_borne",
            "translated",
            "pending",
            "डेंगू मच्छर से फैलता है। पानी जमा न होने दें।",
        ),
    ]
    for sid, lang, topic, origin, status, txt in specs:
        lang_dir = sources_dir / lang
        lang_dir.mkdir(parents=True, exist_ok=True)
        path = lang_dir / f"{sid}.txt"
        path.write_text(txt, encoding="utf-8")
        entries.append(
            {
                "source_id": sid,
                "title": sid,
                "authority": "WHO",
                "url": "https://www.who.int/news-room/fact-sheets/detail/dengue-and-severe-dengue",
                "language": lang,
                "topic": topic,
                "retrieved_at": date(2026, 12, 1).isoformat(),
                "content_hash": compute_file_sha256(path),
                "license_note": "WHO educational attribution",
                "origin": origin,
                "review_status": status,
                "reviewed_by": None,
                "reviewed_at": None,
            }
        )
    (sources_dir / "manifest.yaml").write_text(
        yaml.safe_dump(entries, allow_unicode=True), encoding="utf-8"
    )
    return sources_dir


def test_local_tfidf_embedder_save_and_load(tmp_path: Path) -> None:
    embedder = LocalTfidfEmbedder()
    docs = ["Dengue fever symptoms and prevention", "Oral rehydration salts for diarrhoea"]
    embedder.fit(docs)
    matrix = embedder.embed_texts(docs)
    assert matrix.shape[0] == 2
    assert matrix.dtype == np.float32
    assert np.allclose(np.linalg.norm(matrix, axis=1), 1.0, atol=1e-5)

    embedder.save(tmp_path)
    reloaded = LocalTfidfEmbedder()
    reloaded.load(tmp_path)
    q_vec = reloaded.embed_query("dengue symptoms")
    assert q_vec.shape[0] == matrix.shape[1]


def test_hosted_gemini_embedder_mocked_http(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(EmbeddingError):
        HostedGeminiEmbedder(api_key="")

    def handler(request: httpx.Request) -> httpx.Response:
        assert "batchEmbedContents" in str(request.url)
        assert "key=" not in str(request.url)
        assert request.headers.get("x-goog-api-key") == "fake-key"
        return httpx.Response(200, json={"embeddings": [{"values": [3.0, 4.0]}]})

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client

    class MockClient(httpx.Client):
        def __init__(self, *args: object, **kwargs: object) -> None:
            super().__init__(transport=transport)

    monkeypatch.setattr(httpx, "Client", MockClient)
    try:
        embedder = HostedGeminiEmbedder(api_key="fake-key", model_name="gemini-embedding-001")
        vec = embedder.embed_query("dengue")
        assert vec.shape == (2,)
        assert np.allclose(vec, np.array([0.6, 0.8], dtype=np.float32))
    finally:
        monkeypatch.setattr(httpx, "Client", real_client)


def test_build_index_stable_vs_experimental_and_integrity(tmp_path: Path) -> None:
    sources_dir = _seed_manifest(tmp_path)
    index_dir = tmp_path / "processed"
    settings = Settings(
        app_env="test",
        sources_dir=sources_dir,
        index_dir=index_dir,
        embedding_provider="local",
    )

    # Default stable index includes only origin=original (en)
    meta, per_lang = build_index(settings, include_experimental=False)
    assert meta.document_count == 1
    assert per_lang == {"en": 1}

    verified = verify_index_integrity(index_dir)
    assert verified.chunk_count == meta.chunk_count

    # Including experimental indexes both en and hi
    meta_all, per_lang_all = build_index(settings, include_experimental=True)
    assert meta_all.document_count == 2
    assert per_lang_all == {"en": 1, "hi": 1}

    # Corrupt embeddings row count -> verify_index_integrity raises
    np.save(index_dir / "embeddings.npy", np.zeros((1, meta_all.embedding_dim), dtype=np.float32))
    with pytest.raises(IndexIntegrityError, match="embeddings.npy rows"):
        verify_index_integrity(index_dir)

    assert create_embedder(settings).provider_name == "local"
