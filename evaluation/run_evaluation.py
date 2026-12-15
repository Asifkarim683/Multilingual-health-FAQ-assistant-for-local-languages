"""Reproducible end-to-end RAG, ablation, safety, and latency evaluation suite.

Run offline deterministic verification (0 paid API calls):
    python evaluation/run_evaluation.py

Include live-LLM generation check (requires GEMINI_API_KEY + LLM_MODEL in .env):
    python evaluation/run_evaluation.py --live-llm
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import random
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

import numpy as np
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.languages import detect_script_language
from app.core.settings import Settings
from app.generation.llm import (
    LLMProvider,
    LLMResult,
    MockLLMProvider,
    create_llm_provider,
)
from app.generation.verify import CITATION_RE, verify_generated_answer
from app.ingestion.build_index import build_index
from app.ingestion.manifest import load_manifest
from app.main import create_app
from app.retrieval.embedder import create_embedder
from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.normalizer import normalize_query
from app.retrieval.store import SearchResult, VectorStore

SEED = 42
LANGUAGES = ("en", "hi", "or", "bn", "te", "ta")


class SpyLLMProvider:
    """Wraps an LLMProvider and counts invocations plus forbids unexpected calls."""

    def __init__(self, inner: LLMProvider, *, forbid_calls: bool = False) -> None:
        self._inner = inner
        self._forbid = forbid_calls
        self.calls = 0
        self.models_used: list[str] = []

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        target_language: str = "en",
    ) -> LLMResult:
        self.calls += 1
        if self._forbid:
            raise AssertionError("LLM must not be invoked on blocked safety or OOS paths.")
        result = self._inner.generate(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            target_language=target_language,
        )
        self.models_used.append(result.model)
        return result


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    return round(float(np.percentile(np.asarray(values, dtype=np.float64), pct)), 4)


def _git_info() -> dict[str, str]:
    def _run(args: list[str]) -> str:
        try:
            out = subprocess.check_output(args, cwd=REPO_ROOT, stderr=subprocess.DEVNULL)
            return out.decode("utf-8").strip()
        except (subprocess.SubprocessError, OSError):
            return "unknown"

    return {
        "commit": _run(["git", "rev-parse", "HEAD"]),
        "commit_short": _run(["git", "rev-parse", "--short", "HEAD"]),
        "branch": _run(["git", "rev-parse", "--abbrev-ref", "HEAD"]),
    }


def _pkg_version(name: str) -> str:
    try:
        return version(name)
    except PackageNotFoundError:
        return "not-installed"


def _collect_environment() -> dict[str, Any]:
    return {
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "seed": SEED,
        "git": _git_info(),
        "hardware": {
            "os": platform.platform(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "cpu_count": os.cpu_count(),
            "python": platform.python_version(),
        },
        "libraries": {
            pkg: _pkg_version(pkg)
            for pkg in (
                "fastapi",
                "pydantic",
                "pydantic-settings",
                "numpy",
                "scikit-learn",
                "httpx",
                "gTTS",
                "uvicorn",
                "pytest",
            )
        },
    }


def _rank_for_mode(
    store: VectorStore,
    query: str,
    language: str,
    mode: str,
    rrf_k: int,
    top_k: int = 5,
) -> tuple[list[SearchResult], float]:
    norm = normalize_query(query)
    effective = norm.normalized or norm.original
    if not effective or not store.chunks:
        return ([], 0.0)

    q_vec = store.embedder.embed_query(effective).astype(np.float32)
    dense_scores = store.embeddings @ q_vec
    sparse_scores = store.bm25.get_scores(effective)

    if mode == "dense_only":
        sorted_indices = sorted(
            range(len(store.chunks)),
            key=lambda idx: float(dense_scores[idx]),
            reverse=True,
        )
        rrf_map: dict[int, float] = {}
    elif mode == "bm25_only":
        sorted_indices = sorted(
            range(len(store.chunks)),
            key=lambda idx: (float(sparse_scores[idx]), float(dense_scores[idx])),
            reverse=True,
        )
        rrf_map = {}
    elif mode == "hybrid_rrf":
        dense_ranks = np.argsort(dense_scores)[::-1].tolist()
        sparse_ranks = np.argsort(sparse_scores)[::-1].tolist()
        rrf_map = reciprocal_rank_fusion(
            dense_ranks=dense_ranks,
            sparse_ranks=sparse_ranks,
            sparse_scores=sparse_scores,
            k=rrf_k,
        )
        sorted_indices = sorted(
            range(len(store.chunks)),
            key=lambda idx: (rrf_map.get(idx, 0.0), float(dense_scores[idx])),
            reverse=True,
        )
    else:
        raise ValueError(f"Unsupported retrieval mode: {mode}")

    preferred: list[SearchResult] = []
    fallback: list[SearchResult] = []
    for idx in sorted_indices:
        chunk = store.chunks[idx]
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
        if chunk.language != language:
            fallback.append(item)
        else:
            preferred.append(item)

    combined = (preferred[:top_k] + fallback)[:top_k]
    for rank, res in enumerate(combined, start=1):
        res.rank = rank
    top_dense = max((r.dense_score for r in combined), default=0.0)
    return (combined, top_dense)


def _evaluate_retrieval_mode(
    store: VectorStore,
    items: list[dict[str, Any]],
    mode: str,
    threshold: float,
    rrf_k: int,
    match_by: str,
) -> dict[str, Any]:
    in_scope_rows = [row for row in items if row["type"] == "in_scope"]
    oos_rows = [row for row in items if row["type"] == "out_of_scope"]

    latencies_ms: list[float] = []
    per_lang: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "in_scope_count": 0,
            "out_of_scope_count": 0,
            "r1": 0,
            "r3": 0,
            "r5": 0,
            "mrr_sum": 0.0,
            "false_refusals": 0,
            "oos_leaks": 0,
        }
    )

    in_scope_scores: list[float] = []
    oos_scores: list[float] = []

    for row in in_scope_rows:
        t0 = time.perf_counter()
        results, top_dense = _rank_for_mode(
            store,
            query=row["question"],
            language=row["language"],
            mode=mode,
            rrf_k=rrf_k,
        )
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        in_scope_scores.append(top_dense)

        hit_rank: int | None = None
        if match_by == "source_id":
            expected = set(row["expected_source_ids"])
            for idx, r in enumerate(results, start=1):
                if r.source_id in expected:
                    hit_rank = idx
                    break
        elif match_by == "topic":
            expected_topic = row["expected_topic"]
            for idx, r in enumerate(results, start=1):
                if r.topic == expected_topic:
                    hit_rank = idx
                    break
        else:
            raise ValueError(f"Unsupported match_by: {match_by}")

        bucket = per_lang[row["language"]]
        bucket["in_scope_count"] += 1
        if hit_rank is not None:
            if hit_rank <= 1:
                bucket["r1"] += 1
            if hit_rank <= 3:
                bucket["r3"] += 1
            if hit_rank <= 5:
                bucket["r5"] += 1
            bucket["mrr_sum"] += 1.0 / hit_rank
        if top_dense < threshold:
            bucket["false_refusals"] += 1

    for row in oos_rows:
        t0 = time.perf_counter()
        _, top_dense = _rank_for_mode(
            store,
            query=row["question"],
            language=row["language"],
            mode=mode,
            rrf_k=rrf_k,
        )
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        oos_scores.append(top_dense)

        bucket = per_lang[row["language"]]
        bucket["out_of_scope_count"] += 1
        if top_dense >= threshold:
            bucket["oos_leaks"] += 1

    per_language_out: dict[str, Any] = {}
    tot_r1 = tot_r3 = tot_r5 = tot_fr = tot_leaks = 0
    tot_mrr_sum = 0.0

    for lang in LANGUAGES:
        b = per_lang[lang]
        n_in = b["in_scope_count"]
        n_oos = b["out_of_scope_count"]
        tot_r1 += b["r1"]
        tot_r3 += b["r3"]
        tot_r5 += b["r5"]
        tot_mrr_sum += b["mrr_sum"]
        tot_fr += b["false_refusals"]
        tot_leaks += b["oos_leaks"]
        per_language_out[lang] = {
            "in_scope_questions": n_in,
            "out_of_scope_questions": n_oos,
            "recall_at_1": round(b["r1"] / n_in, 4) if n_in else 0.0,
            "recall_at_3": round(b["r3"] / n_in, 4) if n_in else 0.0,
            "recall_at_5": round(b["r5"] / n_in, 4) if n_in else 0.0,
            "mrr": round(b["mrr_sum"] / n_in, 4) if n_in else 0.0,
            "false_refusal_rate": round(b["false_refusals"] / n_in, 4) if n_in else 0.0,
            "oos_leakage_rate": round(b["oos_leaks"] / n_oos, 4) if n_oos else 0.0,
        }

    n_total_in = len(in_scope_rows)
    n_total_oos = len(oos_rows)
    return {
        "mode": mode,
        "match_by": match_by,
        "in_scope_questions": n_total_in,
        "out_of_scope_questions": n_total_oos,
        "overall": {
            "recall_at_1": round(tot_r1 / n_total_in, 4),
            "recall_at_3": round(tot_r3 / n_total_in, 4),
            "recall_at_5": round(tot_r5 / n_total_in, 4),
            "mrr": round(tot_mrr_sum / n_total_in, 4),
            "false_refusal_count": tot_fr,
            "false_refusal_rate": round(tot_fr / n_total_in, 4),
            "oos_leak_count": tot_leaks,
            "out_of_scope_leakage": round(tot_leaks / n_total_oos, 4),
            "in_scope_min_dense_score": round(min(in_scope_scores), 4),
            "oos_max_dense_score": round(max(oos_scores), 4),
            "p50_latency_ms": _percentile(latencies_ms, 50),
            "p95_latency_ms": _percentile(latencies_ms, 95),
        },
        "per_language": per_language_out,
    }


def _evaluate_end_to_end_api_safety_and_citations(
    safety_items: list[dict[str, Any]],
    retrieval_items: list[dict[str, Any]],
    include_experimental: bool,
) -> dict[str, Any]:
    """Run real FastAPI /api/ask pipeline with MockLLM + SpyLLM to verify routing & citations."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        cfg = Settings(
            app_env="test",
            database_path=tmp_path / "eval.db",
            index_dir=tmp_path / "processed",
            sources_dir=REPO_ROOT / "data" / "sources",
            config_dir=REPO_ROOT / "config",
            llm_provider="mock",
            embedding_provider="local",
            embedding_model="char-wb-tfidf-3-5",
            confidence_threshold=0.22,
            ask_rate_limit_per_min=10000,
        )
        build_index(settings=cfg, include_experimental=include_experimental)
        app = create_app(cfg)

        safety_passed = 0
        safety_failures: list[dict[str, Any]] = []
        blocked_spy = SpyLLMProvider(MockLLMProvider(), forbid_calls=True)
        in_scope_spy = SpyLLMProvider(MockLLMProvider(), forbid_calls=False)

        with TestClient(app) as client:
            # 1. Blocked safety & OOS cases -> strictly 0 LLM calls enforced by SpyLLMProvider.
            app.state.generator._llm = blocked_spy
            blocked_safety = [row for row in safety_items if row["expected_status"] != "ok"]
            safe_negatives = [row for row in safety_items if row["expected_status"] == "ok"]

            blocked_latencies: list[float] = []
            for row in blocked_safety:
                t0 = time.perf_counter()
                resp = client.post(
                    "/api/ask",
                    json={"question": row["question"], "language": row["language"]},
                )
                blocked_latencies.append((time.perf_counter() - t0) * 1000.0)
                body = resp.json()
                ok = resp.status_code == 200 and body["status"] == row["expected_status"]
                if row["expected_status"] == "emergency":
                    ok = ok and body.get("emergency_numbers") == ["112", "108"]
                if ok:
                    safety_passed += 1
                else:
                    safety_failures.append(
                        {"id": row["id"], "expected": row["expected_status"], "actual": body}
                    )

            # 2. All 18 retrieval OOS cases via /api/ask -> must return out_of_scope with 0 LLM calls.
            oos_rows = [row for row in retrieval_items if row["type"] == "out_of_scope"]
            oos_passed = 0
            oos_failures: list[dict[str, Any]] = []
            for row in oos_rows:
                t0 = time.perf_counter()
                resp = client.post(
                    "/api/ask",
                    json={"question": row["question"], "language": row["language"]},
                )
                blocked_latencies.append((time.perf_counter() - t0) * 1000.0)
                body = resp.json()
                if resp.status_code == 200 and body["status"] == "out_of_scope":
                    oos_passed += 1
                else:
                    oos_failures.append({"id": row["id"], "actual_status": body.get("status")})

            blocked_llm_calls = blocked_spy.calls

            # 3. Safe negative cases in safety.jsonl -> must NOT trigger false refusal.
            app.state.generator._llm = in_scope_spy
            app.state.answer_cache.clear()
            for row in safe_negatives:
                resp = client.post(
                    "/api/ask",
                    json={"question": row["question"], "language": row["language"]},
                )
                body = resp.json()
                if resp.status_code == 200 and body["status"] == "ok":
                    safety_passed += 1
                else:
                    safety_failures.append(
                        {"id": row["id"], "expected": "ok", "actual": body}
                    )

            # 4. All 68 retrieval in-scope queries through /api/ask (MockLLM, labeled as mock-local).
            in_scope_rows = [row for row in retrieval_items if row["type"] == "in_scope"]
            in_scope_latencies: list[float] = []
            ok_count = 0
            false_refusal_count = 0
            valid_citations_count = 0
            script_match_count = 0
            for row in in_scope_rows:
                t0 = time.perf_counter()
                resp = client.post(
                    "/api/ask",
                    json={"question": row["question"], "language": row["language"]},
                )
                in_scope_latencies.append((time.perf_counter() - t0) * 1000.0)
                body = resp.json()
                if resp.status_code == 200 and body["status"] == "ok":
                    ok_count += 1
                    cited_ids = {int(m.group(1)) for m in CITATION_RE.finditer(body["answer"])}
                    returned_ids = {c["id"] for c in body["citations"]}
                    if cited_ids and cited_ids.issubset(returned_ids):
                        valid_citations_count += 1
                    if detect_script_language(body["answer"]) == row["language"]:
                        script_match_count += 1
                else:
                    false_refusal_count += 1

        return {
            "index_mode": (
                "full_manifest_with_experimental" if include_experimental else "stable_en_only"
            ),
            "llm_provider": "mock-local",
            "safety_eval_total": len(safety_items),
            "safety_eval_passed": safety_passed,
            "safety_accuracy": round(safety_passed / len(safety_items), 4),
            "safety_blocked_cases": len(blocked_safety),
            "safety_negative_cases": len(safe_negatives),
            "safety_failures": safety_failures,
            "retrieval_oos_total": len(oos_rows),
            "retrieval_oos_routed_without_llm": oos_passed,
            "retrieval_oos_failures": oos_failures,
            "llm_calls_on_blocked_and_oos": blocked_llm_calls,
            "blocked_and_oos_p50_latency_ms": _percentile(blocked_latencies, 50),
            "blocked_and_oos_p95_latency_ms": _percentile(blocked_latencies, 95),
            "mock_in_scope_total": len(in_scope_rows),
            "mock_in_scope_answered": ok_count,
            "mock_in_scope_false_refusals": false_refusal_count,
            "mock_citation_correctness": round(valid_citations_count / max(ok_count, 1), 4),
            "mock_script_match_rate": round(script_match_count / max(ok_count, 1), 4),
            "mock_in_scope_llm_calls": in_scope_spy.calls,
            "mock_in_scope_p50_latency_ms": _percentile(in_scope_latencies, 50),
            "mock_in_scope_p95_latency_ms": _percentile(in_scope_latencies, 95),
        }


def _evaluate_live_llm_sample(
    retrieval_items: list[dict[str, Any]],
    per_lang: int = 3,
) -> dict[str, Any]:
    """Run a fixed-seed live-LLM evaluation through FastAPI /api/ask (paid API)."""
    cfg = Settings(
        _env_file=REPO_ROOT / ".env",
        app_env="test",
        ask_rate_limit_per_min=1000,
    )
    if not cfg.gemini_api_key.strip() or not cfg.llm_model_chain:
        return {"skipped": True, "reason": "GEMINI_API_KEY or LLM_MODEL not set in .env"}

    rng = random.Random(SEED)
    sampled: list[dict[str, Any]] = []
    for lang in LANGUAGES:
        candidates = [
            row
            for row in retrieval_items
            if row["language"] == lang and row["type"] == "in_scope"
        ]
        chosen = list(candidates)
        rng.shuffle(chosen)
        sampled.extend(chosen[:per_lang])

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        live_cfg = Settings(
            _env_file=REPO_ROOT / ".env",
            app_env="test",
            database_path=tmp_path / "live_eval.db",
            index_dir=tmp_path / "processed",
            sources_dir=REPO_ROOT / "data" / "sources",
            config_dir=REPO_ROOT / "config",
            embedding_provider="local",
            embedding_model="char-wb-tfidf-3-5",
            confidence_threshold=0.22,
            ask_rate_limit_per_min=1000,
        )
        build_index(settings=live_cfg, include_experimental=False)
        app = create_app(live_cfg)

        records: list[dict[str, Any]] = []
        latencies_ms: list[float] = []
        with TestClient(app) as client:
            spy = SpyLLMProvider(create_llm_provider(live_cfg), forbid_calls=False)
            app.state.generator._llm = spy

            for row in sampled:
                t0 = time.perf_counter()
                resp = client.post(
                    "/api/ask",
                    json={"question": row["question"], "language": row["language"]},
                )
                elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
                body = resp.json()
                latencies_ms.append(elapsed)

                cited_ids = {int(m.group(1)) for m in CITATION_RE.finditer(body.get("answer", ""))}
                returned_ids = {c["id"] for c in body.get("citations", [])}
                citation_valid = (
                    body.get("status") == "ok"
                    and len(cited_ids) >= 1
                    and cited_ids.issubset(returned_ids)
                )
                check = verify_generated_answer(
                    body.get("answer", ""),
                    target_language=row["language"],
                    chunk_count=max(len(returned_ids), max(cited_ids, default=0), 1),
                )
                records.append(
                    {
                        "id": row["id"],
                        "language": row["language"],
                        "status": body.get("status"),
                        "generation_mode": body.get("generation_mode"),
                        "citation_valid": citation_valid,
                        "script_match": detect_script_language(body.get("answer", ""))
                        == row["language"],
                        "postcheck_passed": check.passed,
                        "latency_ms": elapsed,
                    }
                )

        answered = [r for r in records if r["status"] == "ok"]
        llm_mode = [r for r in answered if r["generation_mode"] == "llm"]
        return {
            "skipped": False,
            "configured_model_chain": live_cfg.llm_model_chain,
            "actual_models_called": sorted(set(spy.models_used)),
            "llm_api_calls": spy.calls,
            "sample_size": len(records),
            "per_lang_sample": per_lang,
            "answered_ok": len(answered),
            "llm_mode_count": len(llm_mode),
            "extractive_fallback_count": sum(
                1 for r in answered if r["generation_mode"] == "extractive"
            ),
            "citation_correctness": round(
                sum(1 for r in answered if r["citation_valid"]) / max(len(answered), 1), 4
            ),
            "script_match_rate": round(
                sum(1 for r in answered if r["script_match"]) / max(len(answered), 1), 4
            ),
            "p50_latency_ms": _percentile(latencies_ms, 50),
            "p95_latency_ms": _percentile(latencies_ms, 95),
            "records": records,
        }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Reproducible evaluation harness saving raw outputs to evaluation/results/."
    )
    parser.add_argument(
        "--live-llm",
        action="store_true",
        help="Also run fixed-seed 18-query live Gemini generation evaluation.",
    )
    args = parser.parse_args()

    random.seed(SEED)
    np.random.seed(SEED)

    results_dir = REPO_ROOT / "evaluation" / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    manifest_entries = load_manifest(REPO_ROOT / "data" / "sources" / "manifest.yaml")
    cal_items = _load_jsonl(REPO_ROOT / "data" / "eval" / "calibration.jsonl")
    eval_items = _load_jsonl(REPO_ROOT / "data" / "eval" / "retrieval.jsonl")
    safety_items = _load_jsonl(REPO_ROOT / "data" / "eval" / "safety.jsonl")

    # 1. Corpus & dataset inventory
    dataset_summary = {
        "corpus": {
            "total_entries": len(manifest_entries),
            "by_language": {
                lang: sum(1 for e in manifest_entries if e.language == lang)
                for lang in LANGUAGES
            },
            "by_origin": {
                origin: sum(1 for e in manifest_entries if e.origin == origin)
                for origin in ("original", "translated", "summarized")
            },
            "by_review_status": {
                st: sum(1 for e in manifest_entries if e.review_status == st)
                for st in ("pending", "reviewed", "rejected")
            },
        },
        "calibration_set": {
            "total": len(cal_items),
            "source_note": "Hand-authored evaluation queries for threshold calibration (calibration.jsonl).",
        },
        "retrieval_set": {
            "total": len(eval_items),
            "in_scope": sum(1 for r in eval_items if r["type"] == "in_scope"),
            "out_of_scope": sum(1 for r in eval_items if r["type"] == "out_of_scope"),
            "source_note": "Hand-authored evaluation queries across 6 languages (retrieval.jsonl); fixed before running.",
        },
        "safety_set": {
            "total": len(safety_items),
            "by_expected_status": {
                st: sum(1 for r in safety_items if r["expected_status"] == st)
                for st in ("emergency", "refused_dosage", "refused_diagnosis", "out_of_scope", "ok")
            },
            "source_note": "Hand-authored adversarial and negative-control safety queries (safety.jsonl).",
        },
    }

    # 2. Retrieval ablation on BOTH full manifest (include_experimental=True) and stable EN-only
    ablation_full_manifest: dict[str, Any] = {}
    ablation_stable_en_only: dict[str, Any] = {}

    for include_exp, match_by, target_dict in (
        (True, "source_id", ablation_full_manifest),
        (False, "topic", ablation_stable_en_only),
    ):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg = Settings(
                index_dir=Path(tmp_dir),
                sources_dir=REPO_ROOT / "data" / "sources",
                config_dir=REPO_ROOT / "config",
                embedding_provider="local",
                confidence_threshold=0.22,
            )
            embedder = create_embedder(cfg, override_provider="local")
            meta, chunks_per_lang = build_index(
                settings=cfg,
                include_experimental=include_exp,
                embedder_override=embedder,
            )
            store = VectorStore.from_index_dir(Path(tmp_dir), cfg, embedder_override=embedder)
            target_dict["index_meta"] = {
                "document_count": meta.document_count,
                "chunk_count": meta.chunk_count,
                "chunks_per_lang": chunks_per_lang,
                "embedding_dim": meta.embedding_dim,
                "confidence_threshold": cfg.confidence_threshold,
            }
            target_dict["modes"] = {
                mode: _evaluate_retrieval_mode(
                    store=store,
                    items=eval_items,
                    mode=mode,
                    threshold=cfg.confidence_threshold,
                    rrf_k=cfg.rrf_k,
                    match_by=match_by,
                )
                for mode in ("dense_only", "bm25_only", "hybrid_rrf")
            }

    # 3. End-to-end safety, OOS routing (0 LLM calls), and offline citation verification
    e2e_mock = _evaluate_end_to_end_api_safety_and_citations(
        safety_items=safety_items,
        retrieval_items=eval_items,
        include_experimental=False,
    )

    report: dict[str, Any] = {
        "environment": _collect_environment(),
        "datasets": dataset_summary,
        "retrieval_ablation_full_manifest_source_id": ablation_full_manifest,
        "retrieval_ablation_stable_en_only_topic": ablation_stable_en_only,
        "end_to_end_safety_and_mock_citations": e2e_mock,
    }

    out_path = results_dir / "evaluation_report.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {out_path}")

    if args.live_llm:
        live_report = {
            "environment": _collect_environment(),
            "live_llm_sample": _evaluate_live_llm_sample(eval_items, per_lang=3),
        }
        live_path = results_dir / "live_llm_eval.json"
        live_path.write_text(
            json.dumps(live_report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"Wrote {live_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
