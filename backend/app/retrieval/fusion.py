"""Reciprocal Rank Fusion (RRF) and context pruning helpers."""

from __future__ import annotations

from collections import defaultdict
from typing import Protocol

import numpy as np


class ScoredChunk(Protocol):
    """Minimal protocol required for context pruning."""

    dense_score: float


def reciprocal_rank_fusion(
    dense_ranks: list[int],
    sparse_ranks: list[int],
    sparse_scores: np.ndarray | None = None,
    k: int = 60,
    w_dense: float = 0.6,
    w_sparse: float = 0.4,
) -> dict[int, float]:
    """Fuse dense and sparse document index rankings using weighted RRF."""
    rrf_scores: dict[int, float] = defaultdict(float)

    for rank, doc_idx in enumerate(dense_ranks, start=1):
        rrf_scores[doc_idx] += w_dense / (k + rank)

    for rank, doc_idx in enumerate(sparse_ranks, start=1):
        if sparse_scores is None or float(sparse_scores[doc_idx]) > 0.0:
            rrf_scores[doc_idx] += w_sparse / (k + rank)

    return dict(rrf_scores)


def prune_context_chunks[T: ScoredChunk](
    results: list[T],
    max_chunks: int = 3,
    min_ratio: float = 0.65,
    min_dense_floor: float = 0.18,
) -> list[T]:
    """Keep at most max_chunks within a relative dense score margin of the top result."""
    if not results:
        return []

    best_dense = max(item.dense_score for item in results)
    cutoff = max(min_dense_floor, best_dense * min_ratio)
    focused = [item for item in results if item.dense_score >= cutoff][:max_chunks]
    return focused if focused else results[: min(2, len(results))]
