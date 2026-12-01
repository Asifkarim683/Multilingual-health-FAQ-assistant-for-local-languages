"""Phase 4 retrieval evaluation and confidence threshold calibration script."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _score_items(
    store: Any,
    items: list[dict[str, Any]],
    rrf_k: int,
) -> list[dict[str, Any]]:
    import numpy as np
    from app.retrieval.fusion import reciprocal_rank_fusion
    from app.retrieval.normalizer import normalize_query
    from app.retrieval.store import SearchResult

    norms = [normalize_query(item["question"]) for item in items]
    query_texts = [n.normalized or n.original for n in norms]
    query_vecs = store.embedder.embed_texts(query_texts).astype(np.float32)

    scored: list[dict[str, Any]] = []
    for idx_item, item in enumerate(items):
        q_text = query_texts[idx_item]
        q_vec = query_vecs[idx_item]
        dense_scores = store.embeddings @ q_vec
        sparse_scores = store.bm25.get_scores(q_text)
        rrf_map = reciprocal_rank_fusion(
            dense_ranks=np.argsort(dense_scores)[::-1].tolist(),
            sparse_ranks=np.argsort(sparse_scores)[::-1].tolist(),
            sparse_scores=sparse_scores,
            k=rrf_k,
        )
        sorted_indices = sorted(
            range(len(store.chunks)),
            key=lambda idx: (rrf_map.get(idx, 0.0), float(dense_scores[idx])),
            reverse=True,
        )
        preferred: list[SearchResult] = []
        fallback: list[SearchResult] = []
        for idx in sorted_indices:
            chunk = store.chunks[idx]
            res = SearchResult(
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
            if chunk.language != item["language"]:
                fallback.append(res)
            else:
                preferred.append(res)
        results = (preferred[:5] + fallback)[:5]

        top_dense = max((r.dense_score for r in results), default=0.0)
        hit_rank = None
        if item["type"] == "in_scope":
            expected = set(item["expected_source_ids"])
            for idx, res in enumerate(results, start=1):
                if res.source_id in expected:
                    hit_rank = idx
                    break
        scored.append(
            {
                "id": item["id"],
                "language": item["language"],
                "type": item["type"],
                "top_dense": top_dense,
                "hit_rank": hit_rank,
            }
        )
    return scored


def _calibrate_threshold(
    scored_cal: list[dict[str, Any]],
    candidates: list[float],
) -> tuple[float, dict[str, float]]:
    best_threshold = candidates[0]
    best_stats: dict[str, float] = {}
    best_score = -1.0

    in_scope = [r for r in scored_cal if r["type"] == "in_scope"]
    oos = [r for r in scored_cal if r["type"] == "out_of_scope"]

    for thr in candidates:
        false_refusals = sum(1 for r in in_scope if r["top_dense"] < thr)
        leakages = sum(1 for r in oos if r["top_dense"] >= thr)
        frr = false_refusals / len(in_scope) if in_scope else 0.0
        leak_rate = leakages / len(oos) if oos else 0.0
        accuracy = 1.0 - (0.5 * frr + 0.5 * leak_rate)
        if accuracy > best_score:
            best_score = accuracy
            best_threshold = thr
            best_stats = {
                "false_refusal_rate": round(frr, 4),
                "out_of_scope_leakage": round(leak_rate, 4),
                "combined_accuracy": round(accuracy, 4),
            }
    return best_threshold, best_stats


def _summarize_eval(scored: list[dict[str, Any]], threshold: float) -> dict[str, Any]:
    in_scope = [r for r in scored if r["type"] == "in_scope"]
    oos = [r for r in scored if r["type"] == "out_of_scope"]

    per_lang: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"total": 0, "r5": 0, "mrr_sum": 0.0, "false_refusal": 0}
    )
    for row in in_scope:
        lang = row["language"]
        per_lang[lang]["total"] += 1
        if row["hit_rank"] is not None:
            per_lang[lang]["r5"] += 1
            per_lang[lang]["mrr_sum"] += 1.0 / row["hit_rank"]
        if row["top_dense"] < threshold:
            per_lang[lang]["false_refusal"] += 1

    lang_report = {}
    for lang, stats in sorted(per_lang.items()):
        tot = stats["total"]
        lang_report[lang] = {
            "recall_at_5": round(stats["r5"] / tot, 4) if tot else 0.0,
            "mrr": round(stats["mrr_sum"] / tot, 4) if tot else 0.0,
            "false_refusal_rate": round(stats["false_refusal"] / tot, 4) if tot else 0.0,
        }

    total_in = len(in_scope)
    total_oos = len(oos)
    overall_r5 = sum(1 for r in in_scope if r["hit_rank"] is not None) / total_in
    overall_mrr = sum(1.0 / r["hit_rank"] for r in in_scope if r["hit_rank"] is not None) / total_in
    frr = sum(1 for r in in_scope if r["top_dense"] < threshold) / total_in
    leakage = sum(1 for r in oos if r["top_dense"] >= threshold) / total_oos if total_oos else 0.0

    return {
        "overall": {
            "recall_at_5": round(overall_r5, 4),
            "mrr": round(overall_mrr, 4),
            "false_refusal_rate": round(frr, 4),
            "out_of_scope_leakage": round(leakage, 4),
            "in_scope_min_score": round(min(r["top_dense"] for r in in_scope), 4),
            "oos_max_score": round(max((r["top_dense"] for r in oos), default=0.0), 4),
        },
        "per_language": lang_report,
    }


def evaluate_provider(
    provider: str,
    env_file: Path | None,
    include_experimental: bool = True,
) -> dict[str, Any]:
    sys.path.insert(0, str(ROOT_DIR / "backend"))
    from app.core.settings import Settings
    from app.ingestion.build_index import build_index
    from app.retrieval.embedder import create_embedder
    from app.retrieval.store import VectorStore

    cal_items = _load_jsonl(ROOT_DIR / "data" / "eval" / "calibration.jsonl")
    eval_items = _load_jsonl(ROOT_DIR / "data" / "eval" / "retrieval.jsonl")

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_index = Path(tmp_dir)
        cfg = (
            Settings(_env_file=env_file, index_dir=tmp_index, embedding_provider=provider)
            if env_file and env_file.exists()
            else Settings(index_dir=tmp_index, embedding_provider=provider)
        )
        embedder = create_embedder(cfg, override_provider=provider)
        meta, _ = build_index(
            settings=cfg,
            include_experimental=include_experimental,
            embedder_override=embedder,
        )
        store = VectorStore.from_index_dir(tmp_index, cfg, embedder_override=embedder)

        scored_cal = _score_items(store, cal_items, rrf_k=cfg.rrf_k)
        candidates = [round(x * 0.02, 2) for x in range(5, 40)]
        threshold, cal_stats = _calibrate_threshold(scored_cal, candidates)

        scored_eval = _score_items(store, eval_items, rrf_k=cfg.rrf_k)
        summary = _summarize_eval(scored_eval, threshold)
        return {
            "provider": provider,
            "model": meta.embedding_model,
            "embedding_dim": meta.embedding_dim,
            "calibrated_threshold": threshold,
            "calibration": cal_stats,
            "evaluation": summary,
        }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate Phase 4 retrieval and calibrate gate.")
    parser.add_argument("--provider", choices=["local", "hosted"], default="local")
    parser.add_argument("--compare", action="store_true", help="Compare local vs hosted.")
    parser.add_argument("--env-file", type=Path, default=ROOT_DIR.parent / ".env")
    args = parser.parse_args()

    providers = ["local", "hosted"] if args.compare else [args.provider]
    reports = [evaluate_provider(p, args.env_file) for p in providers]
    print(json.dumps(reports, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
