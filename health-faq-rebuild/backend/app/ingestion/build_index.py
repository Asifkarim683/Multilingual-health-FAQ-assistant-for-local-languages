"""Index builder and startup integrity verification matching docs/schema.md."""

from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from pydantic import BaseModel

from app.core.settings import Settings
from app.ingestion.chunker import ChunkRecord, chunk_document
from app.ingestion.cleaner import clean_health_text
from app.ingestion.manifest import (
    compute_file_sha256,
    is_eligible_for_stable_index,
    load_manifest,
    validate_manifest,
)
from app.retrieval.embedder import EmbeddingProvider, create_embedder


class IndexBuildError(RuntimeError):
    """Raised when manifest validation or index building fails."""


class IndexIntegrityError(RuntimeError):
    """Raised on startup if chunks, embeddings, and index_meta.json are inconsistent."""


class IndexMetadata(BaseModel):
    """Metadata schema matching docs/schema.md section 3.3."""

    kb_version: str
    built_at: str
    embedding_provider: str
    embedding_model: str
    embedding_dim: int
    document_count: int
    chunk_count: int
    chunk_size_tokens: int = 250
    chunk_overlap_tokens: int = 50
    chunks_sha256: str


def _default_kb_version(built_at: datetime) -> str:
    return f"{built_at.strftime('%Y-%m-%d')}.1"


def build_index(
    settings: Settings,
    include_experimental: bool = False,
    target_chunk_size: int = 250,
    chunk_overlap: int = 50,
    embedder_override: EmbeddingProvider | None = None,
    kb_version: str | None = None,
) -> tuple[IndexMetadata, dict[str, int]]:
    """Validate manifest, clean/chunk eligible docs, compute embeddings, and persist index."""
    sources_dir = settings.resolve_path(settings.sources_dir)
    manifest_path = sources_dir / "manifest.yaml"
    index_dir = settings.resolve_path(settings.index_dir)

    errors = validate_manifest(manifest_path, sources_dir, check_urls=False)
    if errors:
        raise IndexBuildError(f"Manifest validation failed: {errors[0]}")

    entries = load_manifest(manifest_path)
    selected = [
        entry
        for entry in entries
        if (include_experimental and entry.review_status != "rejected")
        or is_eligible_for_stable_index(entry)
    ]
    if not selected:
        raise IndexBuildError("No eligible source documents found in manifest.")

    chunks: list[ChunkRecord] = []
    per_lang: Counter[str] = Counter()
    for entry in selected:
        raw_text = (sources_dir / entry.language / f"{entry.source_id}.txt").read_text(
            encoding="utf-8"
        )
        cleaned = clean_health_text(raw_text)
        doc_chunks = chunk_document(
            source_id=entry.source_id,
            text=cleaned,
            language=entry.language,
            topic=entry.topic,
            section=entry.title,
            target_chunk_size=target_chunk_size,
            chunk_overlap=chunk_overlap,
            start_row=len(chunks),
        )
        chunks.extend(doc_chunks)
        per_lang[entry.language] += len(doc_chunks)

    if not chunks:
        raise IndexBuildError("Chunking produced zero chunks.")

    embedder = embedder_override or create_embedder(settings)
    texts = [chunk.text for chunk in chunks]
    embedder.fit(texts)
    matrix = embedder.embed_texts(texts).astype(np.float32)

    if matrix.shape[0] != len(chunks):
        raise IndexBuildError(
            f"Embedding row count {matrix.shape[0]} != chunk count {len(chunks)}"
        )

    index_dir.mkdir(parents=True, exist_ok=True)
    chunks_path = index_dir / "chunks.jsonl"
    chunks_lines = [chunk.model_dump_json() for chunk in chunks]
    chunks_path.write_text("\n".join(chunks_lines) + "\n", encoding="utf-8")

    embeddings_path = index_dir / "embeddings.npy"
    np.save(embeddings_path, matrix)
    embedder.save(index_dir)

    now_utc = datetime.now(UTC)
    meta = IndexMetadata(
        kb_version=kb_version or _default_kb_version(now_utc),
        built_at=now_utc.isoformat().replace("+00:00", "Z"),
        embedding_provider=embedder.provider_name,
        embedding_model=embedder.model_name,
        embedding_dim=int(matrix.shape[1]) if matrix.ndim == 2 else 0,
        document_count=len(selected),
        chunk_count=len(chunks),
        chunk_size_tokens=target_chunk_size,
        chunk_overlap_tokens=chunk_overlap,
        chunks_sha256=compute_file_sha256(chunks_path),
    )
    meta_path = index_dir / "index_meta.json"
    meta_path.write_text(meta.model_dump_json(indent=2) + "\n", encoding="utf-8")

    return meta, dict(sorted(per_lang.items()))


def verify_index_integrity(index_dir: Path) -> IndexMetadata:
    """Verify index_meta.json, chunks.jsonl, and embeddings.npy row counts match."""
    meta_path = index_dir / "index_meta.json"
    chunks_path = index_dir / "chunks.jsonl"
    embeddings_path = index_dir / "embeddings.npy"

    if not meta_path.exists():
        raise IndexIntegrityError(f"Missing index metadata: {meta_path}")
    if not chunks_path.exists():
        raise IndexIntegrityError(f"Missing chunks file: {chunks_path}")
    if not embeddings_path.exists():
        raise IndexIntegrityError(f"Missing embeddings file: {embeddings_path}")

    meta = IndexMetadata.model_validate_json(meta_path.read_text(encoding="utf-8"))
    actual_sha = compute_file_sha256(chunks_path)
    if actual_sha != meta.chunks_sha256:
        raise IndexIntegrityError(
            f"chunks.jsonl checksum mismatch: expected {meta.chunks_sha256}, got {actual_sha}"
        )

    chunk_lines = [line for line in chunks_path.read_text(encoding="utf-8").splitlines() if line]
    if len(chunk_lines) != meta.chunk_count:
        raise IndexIntegrityError(
            f"chunks.jsonl line count ({len(chunk_lines)}) != chunk_count ({meta.chunk_count})"
        )

    matrix = np.load(embeddings_path, mmap_mode="r")
    if matrix.shape[0] != meta.chunk_count:
        raise IndexIntegrityError(
            f"embeddings.npy rows ({matrix.shape[0]}) != chunk_count ({meta.chunk_count})"
        )

    # Validate JSON structure of first/last chunk line
    json.loads(chunk_lines[0])
    return meta
