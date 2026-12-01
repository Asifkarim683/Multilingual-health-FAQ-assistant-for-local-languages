"""Sentence-boundary-aware document chunker across Latin and Indic scripts."""

from __future__ import annotations

import hashlib
import re

from pydantic import BaseModel

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?।॥])\s+|\n+")
TOKEN_RE = re.compile(r"\w+|[^\w\s]", re.UNICODE)


class ChunkRecord(BaseModel):
    """Chunk schema matching docs/schema.md section 3.2."""

    chunk_id: str
    source_id: str
    language: str
    topic: str
    section: str | None = None
    text: str
    token_count: int
    row: int
    content_hash: str


def split_into_sentences(text: str) -> list[str]:
    """Split text on Latin (. ! ?) and Indic (। ॥) sentence boundaries or line breaks."""
    if not text or not text.strip():
        return []
    parts = [part.strip() for part in SENTENCE_SPLIT_RE.split(text) if part.strip()]
    return parts if parts else [text.strip()]


def approximate_token_count(text: str) -> int:
    """Estimate token count using Unicode word and punctuation boundaries."""
    return len(TOKEN_RE.findall(text))


def compute_text_sha256(text: str) -> str:
    """Compute SHA-256 content hash for a chunk text."""
    return f"sha256:{hashlib.sha256(text.encode('utf-8')).hexdigest()}"


def _trailing_overlap(sentences: list[str], overlap_tokens: int) -> tuple[list[str], int]:
    """Collect trailing sentences whose combined tokens fit within overlap_tokens."""
    kept: list[str] = []
    total = 0
    for sent in reversed(sentences):
        count = approximate_token_count(sent)
        if total + count <= overlap_tokens:
            kept.insert(0, sent)
            total += count
        else:
            break
    return kept, total


def chunk_document(
    source_id: str,
    text: str,
    language: str,
    topic: str,
    section: str | None = None,
    target_chunk_size: int = 250,
    chunk_overlap: int = 50,
    start_row: int = 0,
) -> list[ChunkRecord]:
    """Split text into overlapping sentence-aligned chunks matching schema.md 3.2."""
    sentences = split_into_sentences(text)
    if not sentences:
        return []

    records: list[ChunkRecord] = []
    current: list[str] = []
    current_tokens = 0
    seq = 1
    row_idx = start_row

    for sent in sentences:
        sent_tokens = approximate_token_count(sent)
        if current and current_tokens + sent_tokens > target_chunk_size:
            chunk_text = " ".join(current).strip()
            records.append(
                ChunkRecord(
                    chunk_id=f"{source_id}#{seq:03d}",
                    source_id=source_id,
                    language=language,
                    topic=topic,
                    section=section,
                    text=chunk_text,
                    token_count=approximate_token_count(chunk_text),
                    row=row_idx,
                    content_hash=compute_text_sha256(chunk_text),
                )
            )
            seq += 1
            row_idx += 1
            current, current_tokens = _trailing_overlap(current, chunk_overlap)

        current.append(sent)
        current_tokens += sent_tokens

    if current:
        chunk_text = " ".join(current).strip()
        records.append(
            ChunkRecord(
                chunk_id=f"{source_id}#{seq:03d}",
                source_id=source_id,
                language=language,
                topic=topic,
                section=section,
                text=chunk_text,
                token_count=approximate_token_count(chunk_text),
                row=row_idx,
                content_hash=compute_text_sha256(chunk_text),
            )
        )

    return records
