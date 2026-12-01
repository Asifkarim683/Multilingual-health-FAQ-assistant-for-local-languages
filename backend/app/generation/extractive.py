"""Deterministic extractive fallback answer builder with exact passage citations."""

from __future__ import annotations

from app.api.schemas import Citation
from app.ingestion.chunker import split_into_sentences
from app.ingestion.manifest import ManifestEntry
from app.retrieval.bm25 import tokenize_multilingual
from app.retrieval.store import SearchResult


def build_extractive_answer(
    query: str,
    chunks: list[SearchResult],
    manifest_map: dict[str, ManifestEntry],
    max_sentences: int = 4,
) -> tuple[str, list[Citation]]:
    """Select the highest-overlap sentences from pruned chunks with [n] citations."""
    if not chunks:
        return ("", [])

    query_tokens = set(tokenize_multilingual(query))
    scored_candidates: list[tuple[float, int, int, str]] = []
    seen_sentences: set[str] = set()

    for idx, chunk in enumerate(chunks, start=1):
        sentences = split_into_sentences(chunk.text)
        for sent_pos, sentence in enumerate(sentences):
            clean_sent = " ".join(sentence.split()).strip()
            if len(clean_sent) < 20:
                continue
            norm_key = clean_sent.casefold()
            if norm_key in seen_sentences:
                continue
            seen_sentences.add(norm_key)

            sent_tokens = set(tokenize_multilingual(clean_sent))
            overlap = len(query_tokens & sent_tokens)
            # Prefer query-matching sentences while breaking ties cleanly.
            score = overlap * 2.0 + chunk.dense_score - (idx * 0.05) - (sent_pos * 0.01)
            scored_candidates.append((score, idx, sent_pos, clean_sent))

    if not scored_candidates:
        first_chunk = chunks[0]
        fallback_line = f"{' '.join(first_chunk.text.split())[:280].strip()} [1]."
        entry = manifest_map.get(first_chunk.source_id)
        citation = Citation(
            id=1,
            title=entry.title if entry else first_chunk.source_id,
            authority=entry.authority if entry else "Public Health Source",
            section=first_chunk.section,
            url=entry.url if entry else "https://www.who.int",
        )
        return (fallback_line, [citation])

    scored_candidates.sort(key=lambda item: item[0], reverse=True)
    chosen = scored_candidates[:max_sentences]
    chosen.sort(key=lambda item: (item[1], item[2]))

    lead = f"{chosen[0][3].rstrip('.।॥ ')} [{chosen[0][1]}]."
    bullets = [f"- {sent.rstrip('.।॥ ')} [{cid}]." for _, cid, _, sent in chosen[1:]]
    answer = lead if not bullets else f"{lead}\n\n" + "\n".join(bullets)

    cited_indices = sorted({cid for _, cid, _, _ in chosen})
    citations: list[Citation] = []
    for cid in cited_indices:
        chunk = chunks[cid - 1]
        entry = manifest_map.get(chunk.source_id)
        citations.append(
            Citation(
                id=cid,
                title=entry.title if entry else chunk.source_id,
                authority=entry.authority if entry else "Public Health Source",
                section=chunk.section,
                url=entry.url if entry else "https://www.who.int",
            )
        )
    return (answer, citations)
