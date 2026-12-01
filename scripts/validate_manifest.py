"""CLI script to validate data/sources/manifest.yaml schema, hashes, and optional URLs."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.ingestion.manifest import (  # noqa: E402
    is_eligible_for_stable_index,
    load_manifest,
    validate_manifest,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate v2 knowledge base manifest.")
    parser.add_argument(
        "--manifest",
        type=Path,
        default=ROOT_DIR / "data" / "sources" / "manifest.yaml",
    )
    parser.add_argument(
        "--sources-dir",
        type=Path,
        default=ROOT_DIR / "data" / "sources",
    )
    parser.add_argument(
        "--check-urls",
        action="store_true",
        help="Verify every unique URL returns HTTP 2xx/3xx.",
    )
    args = parser.parse_args()

    errors = validate_manifest(args.manifest, args.sources_dir, check_urls=args.check_urls)
    if errors:
        print("Manifest validation FAILED:")
        for err in errors:
            print(f"  - {err}")
        return 1

    entries = load_manifest(args.manifest)
    by_lang = Counter(e.language for e in entries)
    by_origin = Counter(e.origin for e in entries)
    by_status = Counter(e.review_status for e in entries)
    eligible = sum(1 for e in entries if is_eligible_for_stable_index(e))

    print(f"Manifest validation PASSED ({len(entries)} entries)")
    print(f"  By language: {dict(sorted(by_lang.items()))}")
    print(f"  By origin:   {dict(sorted(by_origin.items()))}")
    print(f"  By review:   {dict(sorted(by_status.items()))}")
    print(f"  Eligible for stable index: {eligible}/{len(entries)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
