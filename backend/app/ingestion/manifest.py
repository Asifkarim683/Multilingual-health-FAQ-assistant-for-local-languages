"""Manifest schema, SHA-256 verification, and provenance validation for v2 knowledge base."""

from __future__ import annotations

import hashlib
import re
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, field_validator

SUPPORTED_LANGUAGES = ("en", "hi", "or", "bn", "te", "ta")
VALID_TOPICS = (
    "vector_borne",
    "diarrhoea_ors",
    "diabetes",
    "hypertension",
    "immunisation",
    "maternal_care",
    "nutrition_anaemia",
    "fever_flu",
    "tb_respiratory",
    "bites_first_aid",
    "water_hepatitis",
    "heat_illness",
    "mental_health",
)

SOURCE_ID_RE = re.compile(r"^[a-z0-9-]+$")
SHA256_RE = re.compile(r"^sha256:[a-f0-9]{64}$")
URL_RE = re.compile(r"^https?://[^\s/$.?#].[^\s]*$")

LanguageCode = Literal["en", "hi", "or", "bn", "te", "ta"]
TopicSlug = Literal[
    "vector_borne",
    "diarrhoea_ors",
    "diabetes",
    "hypertension",
    "immunisation",
    "maternal_care",
    "nutrition_anaemia",
    "fever_flu",
    "tb_respiratory",
    "bites_first_aid",
    "water_hepatitis",
    "heat_illness",
    "mental_health",
]
OriginType = Literal["original", "translated", "summarized"]
ReviewStatus = Literal["pending", "reviewed", "rejected"]


class ManifestEntry(BaseModel):
    """Single source document provenance entry matching docs/schema.md section 3.1."""

    source_id: str
    title: str = Field(min_length=2)
    authority: str = Field(min_length=2)
    url: str
    language: LanguageCode
    topic: TopicSlug
    retrieved_at: date
    content_hash: str
    license_note: str = Field(min_length=3)
    origin: OriginType
    review_status: ReviewStatus
    reviewed_by: str | None = None
    reviewed_at: date | None = None

    @field_validator("source_id")
    @classmethod
    def validate_source_id(cls, value: str) -> str:
        if not SOURCE_ID_RE.match(value):
            raise ValueError(f"source_id must match ^[a-z0-9-]+$: {value!r}")
        return value

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        if not URL_RE.match(value):
            raise ValueError(f"url must be a valid http/https URL: {value!r}")
        return value

    @field_validator("content_hash")
    @classmethod
    def validate_content_hash(cls, value: str) -> str:
        if not SHA256_RE.match(value):
            raise ValueError(f"content_hash must match sha256:<64 hex>: {value!r}")
        return value


def compute_file_sha256(file_path: Path) -> str:
    """Return 'sha256:<hexdigest>' computed from LF-normalised UTF-8 bytes."""
    normalized_bytes = file_path.read_bytes().replace(b"\r\n", b"\n")
    digest = hashlib.sha256(normalized_bytes).hexdigest()
    return f"sha256:{digest}"


def is_eligible_for_stable_index(entry: ManifestEntry) -> bool:
    """Enforce schema.md rule: unreviewed translated/summarized or rejected docs are excluded."""
    if entry.review_status == "rejected":
        return False
    if entry.review_status != "reviewed" and entry.origin in ("translated", "summarized"):
        return False
    return True


def load_manifest(manifest_path: Path) -> list[ManifestEntry]:
    """Load and schema-validate manifest.yaml entries."""
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest file not found: {manifest_path}")

    raw_data = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(raw_data, list) or len(raw_data) == 0:
        raise ValueError("manifest.yaml must be a non-empty YAML list of source entries.")

    entries: list[ManifestEntry] = []
    seen_ids: set[str] = set()
    for idx, item in enumerate(raw_data):
        entry = ManifestEntry.model_validate(item)
        if entry.source_id in seen_ids:
            raise ValueError(f"Duplicate source_id at index {idx}: {entry.source_id}")
        seen_ids.add(entry.source_id)
        entries.append(entry)
    return entries


def check_url_resolvable(url: str, timeout_seconds: int = 10) -> tuple[bool, str]:
    """Check whether a source URL resolves with HTTP 2xx/3xx."""
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            return (200 <= resp.status < 400, f"HTTP {resp.status}")
    except urllib.error.HTTPError as err:
        if err.code == 405:
            get_req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            try:
                with urllib.request.urlopen(get_req, timeout=timeout_seconds) as resp:
                    return (200 <= resp.status < 400, f"HTTP {resp.status}")
            except (urllib.error.URLError, TimeoutError) as get_err:
                return (False, str(get_err))
        return (False, f"HTTP {err.code}")
    except (urllib.error.URLError, TimeoutError) as err:
        return (False, str(err))


def validate_manifest(
    manifest_path: Path,
    sources_dir: Path,
    check_urls: bool = False,
) -> list[str]:
    """Validate schema, unique IDs, file existence, SHA-256 hashes, and optional URL resolution."""
    errors: list[str] = []
    try:
        entries = load_manifest(manifest_path)
    except (FileNotFoundError, ValueError, yaml.YAMLError) as err:
        return [f"Manifest load error: {err}"]

    url_cache: dict[str, tuple[bool, str]] = {}
    for entry in entries:
        text_path = sources_dir / entry.language / f"{entry.source_id}.txt"
        if not text_path.exists():
            errors.append(f"{entry.source_id}: missing text file at {text_path}")
            continue

        if not text_path.read_text(encoding="utf-8").strip():
            errors.append(f"{entry.source_id}: text file is empty at {text_path}")
            continue

        actual_hash = compute_file_sha256(text_path)
        if actual_hash != entry.content_hash:
            errors.append(
                f"{entry.source_id}: hash mismatch "
                f"(manifest={entry.content_hash}, actual={actual_hash})"
            )

        if check_urls:
            if entry.url not in url_cache:
                url_cache[entry.url] = check_url_resolvable(entry.url)
            ok, detail = url_cache[entry.url]
            if not ok:
                errors.append(f"{entry.source_id}: URL unreachable ({entry.url}): {detail}")

    return errors
