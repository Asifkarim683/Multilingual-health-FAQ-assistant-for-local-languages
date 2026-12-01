"""In-process hybrid vector store combining dense cosine search, BM25, and RRF."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from pydantic import BaseModel

from app.core.settings import Settings
from app.ingestion.build_index import IndexMetadata, verify_index_integrity
from app.ingestion.chunker import ChunkRecord
from app.retrieval.bm25 import BM25Index
from app.retrieval.embedder import EmbeddingProvider, create_embedder
from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.normalizer import NormalizationResult, normalize_query


class SearchResult(BaseModel):
    """Single retrieved chunk with dense, sparse, and fused RRF scores."""

    chunk_id: str
    source_id: str
    language: str
    topic: str
    section: str | None = None
    text: str
    dense_score: float
    sparse_score: float
    rrf_score: float
    rank: int


class VectorStore:
    """In-memory hybrid vector + BM25 index loaded from processed artifacts."""

    def __init__(
        self,
        chunks: list[ChunkRecord],
        embeddings: np.ndarray,
        metadata: IndexMetadata,
        embedder: EmbeddingProvider,
        bm25: BM25Index,
    ) -> None:
        self.chunks = chunks
        self.embeddings = embeddings
        self.metadata = metadata
        self.embedder = embedder
        self.bm25 = bm25

    @classmethod
    def from_index_dir(
        cls,
        index_dir: Path,
        settings: Settings,
        embedder_override: EmbeddingProvider | None = None,
    ) -> VectorStore:
        """Load verified chunks, embeddings, embedder state, and build BM25 index."""
        meta = verify_index_integrity(index_dir)
        lines = [
            line
            for line in (index_dir / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
            if line
        ]
        chunks = [ChunkRecord.model_validate_json(line) for line in lines]
        embeddings = np.load(index_dir / "embeddings.npy").astype(np.float32)

        embedder = embedder_override or create_embedder(
            settings, override_provider=meta.embedding_provider
        )
        if meta.embedding_provider == "local":
            embedder.load(index_dir)

        bm25 = BM25Index()
        bm25.fit([chunk.text for chunk in chunks])
        return cls(
            chunks=chunks,
            embeddings=embeddings,
            metadata=meta,
            embedder=embedder,
            bm25=bm25,
        )

    def search(
        self,
        query: str,
        top_k: int = 5,
        lang_filter: str | None = None,
        rrf_k: int = 60,
    ) -> tuple[list[SearchResult], NormalizationResult]:
        """Run normalized hybrid dense + BM25 + RRF search with language preference."""
        norm = normalize_query(query)
        effective_query = norm.normalized or norm.original
        if not effective_query or not self.chunks:
            return ([], norm)

        query_vec = self.embedder.embed_query(effective_query).astype(np.float32)
        dense_scores = self.embeddings @ query_vec
        sparse_scores = self.bm25.get_scores(effective_query)

        dense_ranks = np.argsort(dense_scores)[::-1].tolist()
        sparse_ranks = np.argsort(sparse_scores)[::-1].tolist()
        rrf_map = reciprocal_rank_fusion(
            dense_ranks=dense_ranks,
            sparse_ranks=sparse_ranks,
            sparse_scores=sparse_scores,
            k=rrf_k,
        )
        sorted_indices = sorted(
            range(len(self.chunks)),
            key=lambda idx: (rrf_map.get(idx, 0.0), float(dense_scores[idx])),
            reverse=True,
        )

        preferred: list[SearchResult] = []
        fallback: list[SearchResult] = []
        for idx in sorted_indices:
            chunk = self.chunks[idx]
            item = SearchResult(
                chunk_id=chunk.chunk_id,
                source_id=chunk.source_id,
                language=chunk.language,
                topic=chunk.topic,
                section=chunk.section,
                text=chunk.text,
                dense_score=round(float(dense_scores[idx]), 6),
                sparse_score=round(float(sparse_scores[idx]), 6),
                rrf_score=round(float(rrf_map.get(idx, 0.0)), 6),
                rank=0,
            )
            if lang_filter and chunk.language != lang_filter:
                fallback.append(item)
            else:
                preferred.append(item)

        combined = (preferred[:top_k] + fallback)[:top_k]
        for rank, result in enumerate(combined, start=1):
            result.rank = rank
        return (combined, norm)


def best_dense_score(results: list[SearchResult]) -> float:
    """Return the highest dense cosine similarity among retrieved results."""
    if not results:
        return 0.0
    return max(item.dense_score for item in results)
