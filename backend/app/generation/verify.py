"""Post-generation verification: empty answer, HTML safety, citation map, and script match."""

from __future__ import annotations

import re
import unicodedata

from pydantic import BaseModel

from app.api.schemas import Citation
from app.core.languages import detect_script_language
from app.ingestion.manifest import ManifestEntry
from app.retrieval.store import SearchResult

CITATION_RE = re.compile(r"\[(\d+)\]")
RAW_HTML_RE = re.compile(
    r"<\s*(?:script|iframe|style|object|embed|svg|img|div|span|a\b)[^>]*>",
    re.I,
)

_SCRIPT_BLOCK_MAP: dict[str, tuple[int, int]] = {
    "hi": (0x0900, 0x097F),
    "bn": (0x0980, 0x09FF),
    "or": (0x0B00, 0x0B7F),
    "ta": (0x0B80, 0x0BFF),
    "te": (0x0C00, 0x0C7F),
}


class PostCheckResult(BaseModel):
    """Validation verdict for an LLM-generated answer."""

    passed: bool
    reason: str | None = None
    cleaned_text: str = ""
    cited_ids: list[int] = []


def _target_script_share(text: str, target_language: str) -> float:
    letters = [ch for ch in text if unicodedata.category(ch).startswith("L")]
    if not letters:
        return 0.0
    if target_language == "en":
        latin_count = sum(1 for ch in letters if ord(ch) < 0x0250)
        return latin_count / len(letters)
    bounds = _SCRIPT_BLOCK_MAP.get(target_language)
    if bounds is None:
        return 0.0
    start, end = bounds
    native_count = sum(1 for ch in letters if start <= ord(ch) <= end)
    return native_count / len(letters)


def verify_generated_answer(
    text: str,
    target_language: str,
    chunk_count: int,
) -> PostCheckResult:
    """Verify non-empty output, valid [n] citations, no raw HTML, and target script match."""
    cleaned = unicodedata.normalize("NFC", text or "").strip()
    if len(cleaned) < 12 or not any(unicodedata.category(ch).startswith("L") for ch in cleaned):
        return PostCheckResult(passed=False, reason="empty_answer", cleaned_text=cleaned)

    if RAW_HTML_RE.search(cleaned):
        return PostCheckResult(passed=False, reason="raw_html", cleaned_text=cleaned)

    raw_ids = [int(match.group(1)) for match in CITATION_RE.finditer(cleaned)]
    if not raw_ids:
        return PostCheckResult(passed=False, reason="missing_citations", cleaned_text=cleaned)

    invalid_ids = [cid for cid in raw_ids if cid < 1 or cid > chunk_count]
    if invalid_ids:
        return PostCheckResult(passed=False, reason="invalid_citation_id", cleaned_text=cleaned)

    if detect_script_language(cleaned) != target_language:
        return PostCheckResult(passed=False, reason="wrong_language_script", cleaned_text=cleaned)

    min_share = 0.70 if target_language == "en" else 0.40
    if _target_script_share(cleaned, target_language) < min_share:
        return PostCheckResult(
            passed=False,
            reason="insufficient_target_script",
            cleaned_text=cleaned,
        )

    unique_ids = sorted(set(raw_ids))
    return PostCheckResult(passed=True, cleaned_text=cleaned, cited_ids=unique_ids)


def build_citations(
    chunks: list[SearchResult],
    manifest_map: dict[str, ManifestEntry],
    cited_ids: list[int] | None = None,
) -> list[Citation]:
    """Build OpenAPI Citation objects matching retrieved chunks and [n] markers."""
    allowed = set(cited_ids) if cited_ids else set(range(1, len(chunks) + 1))
    citations: list[Citation] = []
    for idx, chunk in enumerate(chunks, start=1):
        if idx not in allowed:
            continue
        entry = manifest_map.get(chunk.source_id)
        citations.append(
            Citation(
                id=idx,
                title=entry.title if entry else chunk.source_id,
                authority=entry.authority if entry else "Public Health Source",
                section=chunk.section,
                url=entry.url if entry else "https://www.who.int",
            )
        )
    return citations
