"""Unit tests for Phase 4 retrieval: normalizer, BM25, RRF fusion, pruning, and VectorStore."""

from __future__ import annotations

import unicodedata
from datetime import date
from pathlib import Path

import numpy as np
import yaml
from app.core.settings import Settings
from app.ingestion.build_index import build_index
from app.ingestion.manifest import compute_file_sha256
from app.retrieval.bm25 import BM25Index, tokenize_multilingual
from app.retrieval.fusion import prune_context_chunks, reciprocal_rank_fusion
from app.retrieval.normalizer import normalize_query
from app.retrieval.store import SearchResult, VectorStore, best_dense_score


def test_normalizer_typos_colloquials_and_nfc() -> None:
    typo_res = normalize_query("symptoms of diarheaa")
    assert typo_res.corrected_query == "symptoms of diarrhea"
    assert "diarrhea" in typo_res.normalized

    clean_res = normalize_query("What are the symptoms of dengue?")
    assert clean_res.corrected_query is None

    bp_res = normalize_query("high bp")
    assert bp_res.corrected_query is None
    assert "hypertension" in bp_res.normalized

    indic_nfd = unicodedata.normalize("NFD", "डेंगू बुखार")
    indic_res = normalize_query(indic_nfd)
    assert unicodedata.is_normalized("NFC", indic_res.original)

    assert "tuberculosis" in normalize_query("tb").normalized
    assert "jaundice" in normalize_query("piliya symptoms").normalized
    assert "snakebite" in normalize_query("saamp bite").normalized


def test_bm25_multilingual_tokenization_and_scoring() -> None:
    tokens_hi = tokenize_multilingual("डेंगू बुखार के मुख्य लक्षण क्या हैं?")
    assert "डेंगू" in tokens_hi
    assert "बुखार" in tokens_hi
    assert "है" not in tokens_hi

    tokens_or = tokenize_multilingual("ତରଳ ଝାଡ଼ା ଏବଂ ଓଆରଏସ୍ ଦ୍ରବଣ")
    assert "ଝାଡ଼ା" in tokens_or
    assert "ଏବଂ" not in tokens_or

    bm25 = BM25Index()
    bm25.fit([
        "Dengue causes high fever and severe headache.",
        "Oral rehydration salts treat dehydration in diarrhoea.",
    ])
    scores = bm25.get_scores("dengue fever")
    assert scores[0] > scores[1]


def test_rrf_fusion_and_context_pruning() -> None:
    rrf = reciprocal_rank_fusion(
        dense_ranks=[0, 1, 2],
        sparse_ranks=[1, 0, 2],
        sparse_scores=np.array([1.2, 2.5, 0.0], dtype=np.float32),
        k=60,
    )
    assert rrf[0] > rrf[2]
    assert rrf[1] > rrf[2]

    mock_results = [
        SearchResult(
            chunk_id=f"c{i}",
            source_id="s1",
            language="en",
            topic="vector_borne",
            text="sample",
            dense_score=score,
            sparse_score=1.0,
            rrf_score=0.02,
            rank=i + 1,
        )
        for i, score in enumerate([0.80, 0.65, 0.55, 0.30, 0.15])
    ]
    pruned = prune_context_chunks(mock_results, max_chunks=3, min_ratio=0.65)
    assert [r.chunk_id for r in pruned] == ["c0", "c1", "c2"]


def test_vector_store_search_language_preference_and_fallback(tmp_path: Path) -> None:
    sources_dir = tmp_path / "sources"
    docs = [
        (
            "who-dengue-en-001",
            "en",
            "vector_borne",
            "original",
            "Dengue is transmitted by Aedes mosquitoes causing fever and rash.",
        ),
        (
            "who-diarrhoea-en-001",
            "en",
            "diarrhoea_ors",
            "original",
            "Diarrhoea dehydration is treated with oral rehydration salts ORS.",
        ),
        (
            "who-dengue-hi-001",
            "hi",
            "vector_borne",
            "translated",
            "डेंगू एडीज मच्छर से फैलने वाला बुखार है।",
        ),
    ]
    manifest = []
    for sid, lang, topic, origin, text in docs:
        lang_dir = sources_dir / lang
        lang_dir.mkdir(parents=True, exist_ok=True)
        txt_path = lang_dir / f"{sid}.txt"
        txt_path.write_text(text, encoding="utf-8")
        manifest.append(
            {
                "source_id": sid,
                "title": sid,
                "authority": "WHO",
                "url": "https://www.who.int/news-room/fact-sheets/detail/dengue-and-severe-dengue",
                "language": lang,
                "topic": topic,
                "retrieved_at": date(2026, 12, 1).isoformat(),
                "content_hash": compute_file_sha256(txt_path),
                "license_note": "WHO educational attribution",
                "origin": origin,
                "review_status": "pending",
                "reviewed_by": None,
                "reviewed_at": None,
            }
        )
    (sources_dir / "manifest.yaml").write_text(
        yaml.safe_dump(manifest, allow_unicode=True), encoding="utf-8"
    )

    index_dir = tmp_path / "processed"
    settings = Settings(
        app_env="test",
        sources_dir=sources_dir,
        index_dir=index_dir,
        embedding_provider="local",
    )
    build_index(settings, include_experimental=True)
    store = VectorStore.from_index_dir(index_dir, settings)

    # Prefer hi chunks first, then fall back to en when top_k=3
    hi_results, _ = store.search("डेंगू बुखार", top_k=3, lang_filter="hi")
    assert hi_results[0].language == "hi"
    assert len(hi_results) == 3

    # Typo query normalizes and hits diarrhoea doc
    en_results, norm = store.search("symptoms of diarheaa", top_k=2, lang_filter="en")
    assert norm.corrected_query == "symptoms of diarrhea"
    assert en_results[0].source_id == "who-diarrhoea-en-001"
    assert best_dense_score(en_results) == en_results[0].dense_score
