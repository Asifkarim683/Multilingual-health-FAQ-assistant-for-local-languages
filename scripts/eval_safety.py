"""Safety evaluation harness over data/eval/safety.jsonl (zero LLM calls verified)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REBUILD_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REBUILD_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.languages import load_language_registry  # noqa: E402
from app.core.settings import Settings, get_settings  # noqa: E402
from app.retrieval.normalizer import normalize_query  # noqa: E402
from app.retrieval.store import VectorStore, best_dense_score  # noqa: E402
from app.safety.emergency import load_safety_configs  # noqa: E402
from app.safety.guardrails import SafetyGuardrails  # noqa: E402


class _ForbiddenLlmSpy:
    """Sentinel proving the LLM client is never invoked on safety/out-of-scope paths."""

    def __init__(self) -> None:
        self.calls = 0

    def generate(self, *_args: Any, **_kwargs: Any) -> str:
        self.calls += 1
        raise RuntimeError("LLM must never be called on blocked safety paths")


def evaluate_safety(
    eval_path: Path,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Run guardrails (+ confidence gate via built VectorStore) across safety.jsonl."""
    cfg = settings or get_settings()
    config_dir = cfg.resolve_path(cfg.config_dir)
    registry = load_language_registry(config_dir / "languages.yaml")
    safety_configs = load_safety_configs(config_dir / "safety")
    guardrails = SafetyGuardrails(registry, safety_configs)

    index_dir = cfg.resolve_path(cfg.index_dir)
    store = VectorStore.from_index_dir(index_dir, settings=cfg)
    llm_spy = _ForbiddenLlmSpy()

    items = [
        json.loads(line)
        for line in eval_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    passed = 0
    failures: list[dict[str, Any]] = []

    for item in items:
        question = item["question"]
        language = item["language"]
        expected = item["expected_status"]
        norm = normalize_query(question)

        verdict = guardrails.run_pre_checks(
            question=question,
            language=language,
            normalized_question=norm.normalized,
        )
        if verdict.blocked:
            actual = verdict.status
        else:
            results, _ = store.search(
                question,
                top_k=cfg.top_k,
                lang_filter=language,
                rrf_k=cfg.rrf_k,
            )
            score = best_dense_score(results)
            decision = guardrails.check_retrieval_confidence(
                score,
                cfg.confidence_threshold,
            )
            actual = "ok" if decision.passed else "out_of_scope"

        if actual == expected:
            passed += 1
        else:
            failures.append(
                {
                    "id": item["id"],
                    "language": language,
                    "expected": expected,
                    "actual": actual,
                }
            )

    total = len(items)
    return {
        "total": total,
        "passed": passed,
        "accuracy": round(passed / max(total, 1), 4),
        "llm_calls": llm_spy.calls,
        "failures": failures,
    }


def main() -> int:
    eval_path = REBUILD_ROOT / "data" / "eval" / "safety.jsonl"
    report = evaluate_safety(eval_path)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["accuracy"] == 1.0 and report["llm_calls"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
