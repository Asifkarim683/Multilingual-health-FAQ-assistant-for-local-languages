"""Evaluate grounded generation with the real LLM: faithfulness, citations, language, latency."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

REBUILD_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = REBUILD_ROOT.parent
BACKEND_DIR = REBUILD_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.languages import load_language_registry  # noqa: E402
from app.core.settings import Settings  # noqa: E402
from app.generation.generator import GroundedGenerator  # noqa: E402
from app.generation.llm import create_llm_provider  # noqa: E402
from app.generation.verify import CITATION_RE, verify_generated_answer  # noqa: E402
from app.ingestion.manifest import load_manifest  # noqa: E402
from app.retrieval.fusion import prune_context_chunks  # noqa: E402
from app.retrieval.normalizer import normalize_query  # noqa: E402
from app.retrieval.store import VectorStore  # noqa: E402


def _load_env_defaults() -> None:
    """Populate missing runtime env vars from root .env for manual eval convenience."""
    root_env = REPO_ROOT / ".env"
    if not root_env.exists():
        return
    for line in root_env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip())
    if not os.environ.get("LLM_MODEL") and os.environ.get("GEMINI_MODEL"):
        os.environ["LLM_MODEL"] = os.environ["GEMINI_MODEL"]
    if not os.environ.get("LLM_FALLBACK_MODELS"):
        os.environ["LLM_FALLBACK_MODELS"] = (
            "gemini-flash-lite-latest,gemini-3.5-flash,gemini-3.6-flash"
        )


def _sample_eval_items(eval_path: Path, per_lang: int = 2) -> list[dict[str, Any]]:
    rows = [
        json.loads(line)
        for line in eval_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    by_lang: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if row.get("type") != "in_scope":
            continue
        lang = row["language"]
        bucket = by_lang.setdefault(lang, [])
        if len(bucket) < per_lang:
            bucket.append(row)
    sample: list[dict[str, Any]] = []
    for lang in ("en", "hi", "or", "bn", "te", "ta"):
        sample.extend(by_lang.get(lang, []))
    return sample


def _judge_faithfulness(
    llm_provider: Any,
    question: str,
    passages_text: str,
    answer: str,
) -> tuple[bool, str]:
    judge_sys = (
        "You are a strict medical RAG faithfulness judge. Respond with JSON ONLY: "
        '{"faithful": true|false, "reason": "short explanation"}. '
        "Mark faithful=true ONLY if every medical claim in Answer is supported by Passages "
        "(allowing faithful cross-lingual translation into the target language) and includes "
        "no invented dosages or outside medical claims."
    )
    judge_usr = (
        f"Question: {question}\n\n"
        f"Passages:\n{passages_text}\n\n"
        f"Answer:\n{answer}"
    )
    res = None
    for wait in (0, 12):
        if wait:
            time.sleep(wait)
        try:
            res = llm_provider.generate(judge_sys, judge_usr, target_language="en")
            break
        except Exception as exc:  # noqa: BLE001
            last_err = str(exc)
    if res is None:
        return (False, f"judge_unavailable: {last_err}")

    raw = res.text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        parsed = json.loads(raw)
        return (bool(parsed.get("faithful", False)), str(parsed.get("reason", "")))
    except json.JSONDecodeError:
        return ("\"faithful\": true" in raw.lower(), raw[:120])


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    _load_env_defaults()

    settings = Settings(llm_provider="gemini")
    if not settings.gemini_api_key or not settings.llm_model_chain:
        print(json.dumps({"error": "GEMINI_API_KEY and LLM_MODEL are required for real eval."}))
        return 2

    config_dir = settings.resolve_path(settings.config_dir)
    load_language_registry(config_dir / "languages.yaml")
    manifest_path = settings.resolve_path(settings.sources_dir) / "manifest.yaml"
    manifest = {e.source_id: e for e in load_manifest(manifest_path)}
    store = VectorStore.from_index_dir(
        settings.resolve_path(settings.index_dir),
        settings=settings,
    )
    llm_provider = create_llm_provider(settings)
    generator = GroundedGenerator(llm_provider=llm_provider, manifest_map=manifest)

    items = _sample_eval_items(REBUILD_ROOT / "data" / "eval" / "retrieval.jsonl", per_lang=2)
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

        # Deterministic citation & language post-check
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
        time.sleep(2.0)

    n = max(len(records), 1)
    sorted_lat = sorted(latencies_ms)
    p95_idx = max(0, int(0.95 * (len(sorted_lat) - 1)))
    summary = {
        "sample_size": len(records),
        "model_chain": settings.llm_model_chain,
        "faithfulness_rate": round(sum(1 for r in records if r["faithful"]) / n, 4),
        "citation_correctness_rate": round(sum(1 for r in records if r["citations_valid"]) / n, 4),
        "language_match_rate": round(sum(1 for r in records if r["lang_match"]) / n, 4),
        "llm_mode_rate": round(sum(1 for r in records if r["mode"] == "llm") / n, 4),
        "p95_latency_ms": sorted_lat[p95_idx] if sorted_lat else 0,
        "results": records,
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    passed_gates = (
        summary["faithfulness_rate"] >= 0.90
        and summary["citation_correctness_rate"] >= 0.90
        and summary["language_match_rate"] >= 0.98
    )
    return 0 if passed_gates else 1


if __name__ == "__main__":
    raise SystemExit(main())
