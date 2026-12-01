"""Unified release evaluation script covering retrieval, safety, and real-LLM generation."""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REBUILD_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = REBUILD_ROOT.parent
BACKEND_DIR = REBUILD_ROOT / "backend"
SCRIPTS_DIR = REBUILD_ROOT / "scripts"
for p in (BACKEND_DIR, SCRIPTS_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.core.languages import load_language_registry  # noqa: E402
from app.core.settings import Settings  # noqa: E402
from app.generation.generator import GroundedGenerator  # noqa: E402
from app.generation.llm import create_llm_provider  # noqa: E402
from app.generation.verify import CITATION_RE, verify_generated_answer  # noqa: E402
from app.ingestion.manifest import load_manifest  # noqa: E402
from app.retrieval.fusion import prune_context_chunks  # noqa: E402
from app.retrieval.normalizer import normalize_query  # noqa: E402
from app.retrieval.store import VectorStore  # noqa: E402
from eval_generation import _judge_faithfulness, _load_env_defaults, _sample_eval_items  # noqa: E402
from eval_retrieval import evaluate_provider  # noqa: E402
from eval_safety import evaluate_safety  # noqa: E402


def _run_live_generation_sample(settings: Settings, per_lang: int = 3) -> dict[str, Any]:
    manifest_path = settings.resolve_path(settings.sources_dir) / "manifest.yaml"
    manifest = {e.source_id: e for e in load_manifest(manifest_path)}
    store = VectorStore.from_index_dir(
        settings.resolve_path(settings.index_dir),
        settings=settings,
    )
    llm_provider = create_llm_provider(settings)
    generator = GroundedGenerator(llm_provider=llm_provider, manifest_map=manifest)

    eval_file = REBUILD_ROOT / "data" / "eval" / "retrieval.jsonl"
    items = _sample_eval_items(eval_file, per_lang=per_lang)
    records: list[dict[str, Any]] = []
    latencies_ms: list[int] = []

    for item in items:
        t0 = time.perf_counter()
        norm = normalize_query(item["question"])
        chunks, _ = store.search(
            item["question"],
            top_k=settings.top_k,
            lang_filter=item["language"],
            rrf_k=settings.rrf_k,
        )
        gen = generator.generate(
            question=item["question"],
            normalized_query=norm.normalized,
            target_language=item["language"],
            retrieved_chunks=chunks,
        )
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        latencies_ms.append(elapsed_ms)

        check = verify_generated_answer(gen.answer, item["language"], chunk_count=len(chunks))
        marker_ids = {int(m.group(1)) for m in CITATION_RE.finditer(gen.answer)}
        cit_ids = {c.id for c in gen.citations}
        citations_valid = bool(gen.citations) and marker_ids.issubset(cit_ids)
        lang_match = check.passed and gen.generation_mode == "llm"

        pruned_for_judge = prune_context_chunks(chunks, max_chunks=3)
        passages_str = "\n".join(f"[{i}] {c.text}" for i, c in enumerate(pruned_for_judge, start=1))
        faithful, judge_reason = _judge_faithfulness(
            llm_provider, item["question"], passages_str, gen.answer
        )

        records.append(
            {
                "id": item["id"],
                "language": item["language"],
                "mode": gen.generation_mode,
                "model": gen.model_used,
                "retried": gen.retried,
                "latency_ms": elapsed_ms,
                "lang_match": lang_match,
                "citations_valid": citations_valid,
                "faithful": faithful,
                "judge_reason": judge_reason,
            }
        )
        time.sleep(4.0)

    n = max(len(records), 1)
    sorted_lat = sorted(latencies_ms)
    p95_idx = max(0, int(0.95 * (len(sorted_lat) - 1)))
    return {
        "sample_size": len(records),
        "model_chain": settings.llm_model_chain,
        "faithfulness_rate": round(sum(1 for r in records if r["faithful"]) / n, 4),
        "citation_correctness_rate": round(sum(1 for r in records if r["citations_valid"]) / n, 4),
        "language_match_rate": round(sum(1 for r in records if r["lang_match"]) / n, 4),
        "llm_mode_rate": round(sum(1 for r in records if r["mode"] == "llm") / n, 4),
        "p95_latency_ms": sorted_lat[p95_idx] if sorted_lat else 0,
        "results": records,
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    _load_env_defaults()

    settings = Settings(llm_provider="gemini")
    load_language_registry(settings.resolve_path(settings.config_dir) / "languages.yaml")

    retrieval_report = evaluate_provider(
        "local",
        REBUILD_ROOT / "data" / "eval" / "calibration.jsonl",
        REBUILD_ROOT / "data" / "eval" / "retrieval.jsonl",
    )
    safety_report = evaluate_safety(REBUILD_ROOT / "data" / "eval" / "safety.jsonl")

    if not settings.gemini_api_key or not settings.llm_model_chain:
        print(json.dumps({"error": "GEMINI_API_KEY and LLM_MODEL are required for real eval."}))
        return 2

    generation_report = _run_live_generation_sample(settings, per_lang=3)

    ret_eval = retrieval_report["evaluation"]
    min_lang_recall = min(
        v["recall_at_5"] for v in ret_eval["per_language"].values()
    )
    gates = {
        "recall_at_5_min_lang_ge_85pct": min_lang_recall >= 0.85,
        "faithfulness_ge_90pct": generation_report["faithfulness_rate"] >= 0.90,
        "citation_correctness_ge_90pct": generation_report["citation_correctness_rate"] >= 0.90,
        "safety_accuracy_100pct": safety_report["accuracy"] == 1.0,
        "false_refusal_le_10pct": ret_eval["overall"]["false_refusal_rate"] <= 0.10,
        "language_match_ge_98pct": generation_report["language_match_rate"] >= 0.98,
        "p95_latency_lt_8000ms": generation_report["p95_latency_ms"] < 8000,
    }

    report = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "retrieval": retrieval_report,
        "safety": safety_report,
        "generation": generation_report,
        "gates": gates,
        "all_gates_passed": all(gates.values()),
    }
    if os.environ.get("RUN_EVAL_JSON_OUT"):
        Path(os.environ["RUN_EVAL_JSON_OUT"]).write_text(
            json.dumps(report, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["all_gates_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
