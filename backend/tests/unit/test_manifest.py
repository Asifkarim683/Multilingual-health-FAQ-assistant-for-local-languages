"""Unit tests for v2 knowledge base manifest schema, hashes, and review rules."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
import yaml
from app.ingestion.manifest import (
    SUPPORTED_LANGUAGES,
    VALID_TOPICS,
    ManifestEntry,
    compute_file_sha256,
    is_eligible_for_stable_index,
    load_manifest,
    validate_manifest,
)
from pydantic import ValidationError

REBUILD_ROOT = Path(__file__).resolve().parents[3]


def _make_entry(
    tmp_path: Path,
    source_id: str = "who-dengue-en-001",
    language: str = "en",
    topic: str = "vector_borne",
    origin: str = "original",
    review_status: str = "pending",
    text: str = "Dengue is transmitted by Aedes mosquitoes.\n",
) -> dict[str, object]:
    lang_dir = tmp_path / "sources" / language
    lang_dir.mkdir(parents=True, exist_ok=True)
    text_path = lang_dir / f"{source_id}.txt"
    text_path.write_text(text, encoding="utf-8")
    return {
        "source_id": source_id,
        "title": "Dengue guidance",
        "authority": "WHO",
        "url": "https://www.who.int/news-room/fact-sheets/detail/dengue-and-severe-dengue",
        "language": language,
        "topic": topic,
        "retrieved_at": date(2026, 12, 1).isoformat(),
        "content_hash": compute_file_sha256(text_path),
        "license_note": "Public health guidance, attribution to source",
        "origin": origin,
        "review_status": review_status,
        "reviewed_by": "Reviewer A" if review_status == "reviewed" else None,
        "reviewed_at": date(2026, 12, 1).isoformat() if review_status == "reviewed" else None,
    }


def test_manifest_entry_rejects_invalid_fields(tmp_path: Path) -> None:
    base = _make_entry(tmp_path)
    ManifestEntry.model_validate(base)

    with pytest.raises(ValidationError):
        ManifestEntry.model_validate({**base, "source_id": "INVALID_ID"})

    with pytest.raises(ValidationError):
        ManifestEntry.model_validate({**base, "topic": "unknown_topic"})

    with pytest.raises(ValidationError):
        ManifestEntry.model_validate({**base, "language": "fr"})

    with pytest.raises(ValidationError):
        ManifestEntry.model_validate({**base, "content_hash": "md5:1234"})


def test_duplicate_source_id_rejected(tmp_path: Path) -> None:
    entry = _make_entry(tmp_path)
    manifest_path = tmp_path / "manifest.yaml"
    manifest_path.write_text(yaml.safe_dump([entry, entry]), encoding="utf-8")

    with pytest.raises(ValueError, match="Duplicate source_id"):
        load_manifest(manifest_path)


def test_validate_manifest_detects_missing_file_and_hash_mismatch(tmp_path: Path) -> None:
    entry = _make_entry(tmp_path)
    manifest_path = tmp_path / "manifest.yaml"
    manifest_path.write_text(yaml.safe_dump([entry]), encoding="utf-8")

    sources_dir = tmp_path / "sources"
    assert validate_manifest(manifest_path, sources_dir, check_urls=False) == []

    # Mutate file to trigger hash mismatch
    text_path = sources_dir / "en" / "who-dengue-en-001.txt"
    text_path.write_text("Modified content.\n", encoding="utf-8")
    errors = validate_manifest(manifest_path, sources_dir, check_urls=False)
    assert len(errors) == 1
    assert "hash mismatch" in errors[0]

    # Delete file to trigger missing file
    text_path.unlink()
    errors = validate_manifest(manifest_path, sources_dir, check_urls=False)
    assert len(errors) == 1
    assert "missing text file" in errors[0]

    # Line-ending invariance: CRLF vs LF produces the exact same SHA-256 hash.
    lf_path = sources_dir / "en" / "lf_sample.txt"
    crlf_path = sources_dir / "en" / "crlf_sample.txt"
    lf_path.write_bytes(b"line one\nline two\n")
    crlf_path.write_bytes(b"line one\r\nline two\r\n")
    assert compute_file_sha256(lf_path) == compute_file_sha256(crlf_path)


def test_stable_index_eligibility_rule(tmp_path: Path) -> None:
    orig_pending = ManifestEntry.model_validate(
        _make_entry(tmp_path, source_id="orig-1", origin="original", review_status="pending")
    )
    trans_pending = ManifestEntry.model_validate(
        _make_entry(tmp_path, source_id="trans-1", origin="translated", review_status="pending")
    )
    summ_pending = ManifestEntry.model_validate(
        _make_entry(tmp_path, source_id="summ-1", origin="summarized", review_status="pending")
    )
    trans_reviewed = ManifestEntry.model_validate(
        _make_entry(tmp_path, source_id="trans-2", origin="translated", review_status="reviewed")
    )
    orig_rejected = ManifestEntry.model_validate(
        _make_entry(tmp_path, source_id="orig-2", origin="original", review_status="rejected")
    )

    assert is_eligible_for_stable_index(orig_pending) is True
    assert is_eligible_for_stable_index(trans_pending) is False
    assert is_eligible_for_stable_index(summ_pending) is False
    assert is_eligible_for_stable_index(trans_reviewed) is True
    assert is_eligible_for_stable_index(orig_rejected) is False


def test_repo_manifest_is_valid_offline() -> None:
    manifest_path = REBUILD_ROOT / "data" / "sources" / "manifest.yaml"
    sources_dir = REBUILD_ROOT / "data" / "sources"

    errors = validate_manifest(manifest_path, sources_dir, check_urls=False)
    assert errors == []

    entries = load_manifest(manifest_path)
    assert {e.language for e in entries} == set(SUPPORTED_LANGUAGES)
    assert {e.topic for e in entries} == set(VALID_TOPICS)
