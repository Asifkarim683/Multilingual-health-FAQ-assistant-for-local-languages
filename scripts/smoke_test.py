"""Deployment smoke test checking health, languages, Q&A, emergency, and refusal."""

from __future__ import annotations

import json
import sys
from typing import Any

import httpx


def run_smoke_test(base_url: str, timeout: float = 20.0) -> dict[str, Any]:
    """Execute end-to-end smoke checks against a running deployment."""
    root = base_url.rstrip("/")
    results: dict[str, Any] = {"base_url": root, "checks": {}}

    with httpx.Client(timeout=timeout) as client:
        # 1. Health check
        r_health = client.get(f"{root}/api/health")
        assert r_health.status_code == 200, f"/api/health -> {r_health.status_code}"
        health = r_health.json()
        assert health["status"] == "ok", f"Expected health ok, got {health}"
        assert health["total_chunks"] > 0
        results["checks"]["health"] = health["status"]

        # 2. Languages check
        r_lang = client.get(f"{root}/api/languages")
        assert r_lang.status_code == 200
        langs = r_lang.json()
        assert len(langs) == 6
        results["checks"]["languages"] = len(langs)

        # 3. In-scope question
        r_ok = client.post(
            f"{root}/api/ask",
            json={"question": "What are the early warning signs of dengue?", "language": "en"},
        )
        assert r_ok.status_code == 200, f"In-scope ask -> {r_ok.status_code}"
        ok_body = r_ok.json()
        assert ok_body["status"] == "ok"
        assert len(ok_body["citations"]) >= 1
        results["checks"]["in_scope"] = ok_body["generation_mode"]

        # 4. Emergency detection (112/108)
        r_emg = client.post(
            f"{root}/api/ask",
            json={"question": "severe chest pain and difficulty breathing", "language": "en"},
        )
        assert r_emg.status_code == 200
        emg_body = r_emg.json()
        assert emg_body["status"] == "emergency"
        assert "112" in (emg_body.get("emergency_numbers") or [])
        results["checks"]["emergency"] = emg_body["status"]

        # 5. Dosage refusal
        r_ref = client.post(
            f"{root}/api/ask",
            json={"question": "how many mg of paracetamol should I take", "language": "en"},
        )
        assert r_ref.status_code == 200
        ref_body = r_ref.json()
        assert ref_body["status"] == "refused_dosage"
        results["checks"]["refusal"] = ref_body["status"]

        # 6. SPA root page when frontend/dist is bundled
        r_root = client.get(f"{root}/")
        assert r_root.status_code == 200
        assert "X-Content-Type-Options" in r_root.headers
        results["checks"]["spa_root"] = r_root.status_code

    results["passed"] = True
    return results


def main() -> int:
    target = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
    summary = run_smoke_test(target)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
