"""CLI entrypoint to build the v2 knowledge base chunks, embeddings, and metadata."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent


def main() -> int:
    sys.path.insert(0, str(ROOT_DIR / "backend"))
    from app.core.settings import get_settings
    from app.ingestion.build_index import build_index
    from app.retrieval.embedder import create_embedder
    parser = argparse.ArgumentParser(description="Build v2 knowledge base index.")
    parser.add_argument(
        "--include-experimental",
        action="store_true",
        help="Include unreviewed translated/summarized manifest documents.",
    )
    parser.add_argument(
        "--provider",
        choices=["local", "hosted"],
        default=None,
        help="Override EMBEDDING_PROVIDER from settings.",
    )
    args = parser.parse_args()

    settings = get_settings()
    embedder = create_embedder(settings, override_provider=args.provider)
    meta, per_lang = build_index(
        settings=settings,
        include_experimental=args.include_experimental,
        embedder_override=embedder,
    )

    print("Index build completed successfully:")
    print(f"  kb_version:         {meta.kb_version}")
    print(f"  embedding_provider: {meta.embedding_provider} ({meta.embedding_model})")
    print(f"  embedding_dim:      {meta.embedding_dim}")
    print(f"  document_count:     {meta.document_count}")
    print(f"  chunk_count:        {meta.chunk_count}")
    print(f"  chunks_per_lang:    {per_lang}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
