"""Grounded answer generation pipeline: context pruning, LLM retry, and extractive fallback."""

from __future__ import annotations

import logging
from typing import Literal

from pydantic import BaseModel

from app.api.schemas import Citation
from app.generation.extractive import build_extractive_answer
from app.generation.llm import LLMError, LLMProvider
from app.generation.prompt import PROMPT_VERSION, build_prompts
from app.generation.verify import build_citations, verify_generated_answer
from app.ingestion.manifest import ManifestEntry
from app.retrieval.fusion import prune_context_chunks
from app.retrieval.store import SearchResult

logger = logging.getLogger("app.generation.generator")


class GenerationResult(BaseModel):
    """Final grounded answer payload returned to /api/ask."""

    answer: str
    generation_mode: Literal["llm", "extractive"]
    citations: list[Citation]
    model_used: str | None = None
    prompt_version: str = PROMPT_VERSION
    retried: bool = False
    fallback_reason: str | None = None


class GroundedGenerator:
    """Orchestrates passage pruning, grounded LLM calls, post-checks, and extractive fallback."""

    def __init__(
        self,
        llm_provider: LLMProvider,
        manifest_map: dict[str, ManifestEntry],
        max_context_chunks: int = 3,
    ) -> None:
        self._llm = llm_provider
        self._manifest_map = manifest_map
        self._max_context_chunks = max_context_chunks

    def generate(
        self,
        question: str,
        normalized_query: str,
        target_language: str,
        retrieved_chunks: list[SearchResult],
    ) -> GenerationResult:
        """Produce a cited grounded answer, retrying once on check failure or falling back."""
        pruned = prune_context_chunks(
            retrieved_chunks,
            max_chunks=self._max_context_chunks,
        )
        if not pruned:
            return GenerationResult(
                answer="",
                generation_mode="extractive",
                citations=[],
                fallback_reason="no_context_chunks",
            )

        retry_reason: str | None = None
        retried = False
        last_model: str | None = None

        for attempt in range(2):
            system_prompt, user_prompt = build_prompts(
                question=question,
                target_language=target_language,
                chunks=pruned,
                manifest_map=self._manifest_map,
                retry_reason=retry_reason,
            )
            try:
                llm_out = self._llm.generate(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    target_language=target_language,
                )
                last_model = llm_out.model
            except LLMError as exc:
                logger.warning(
                    "llm_unavailable_fallback_to_extractive",
                    extra={"extra_fields": {"reason": str(exc)}},
                )
                return self._extractive_fallback(
                    normalized_query=normalized_query,
                    pruned=pruned,
                    retried=retried,
                    fallback_reason="provider_unavailable",
                )

            check = verify_generated_answer(
                llm_out.text,
                target_language=target_language,
                chunk_count=len(pruned),
            )
            if check.passed:
                return GenerationResult(
                    answer=check.cleaned_text,
                    generation_mode="llm",
                    citations=build_citations(pruned, self._manifest_map, check.cited_ids),
                    model_used=last_model,
                    prompt_version=PROMPT_VERSION,
                    retried=retried,
                )

            retry_reason = check.reason or "verification_failed"
            retried = attempt == 0
            logger.warning(
                "generation_postcheck_failed",
                extra={"extra_fields": {"attempt": attempt + 1, "reason": retry_reason}},
            )

        return self._extractive_fallback(
            normalized_query=normalized_query,
            pruned=pruned,
            retried=True,
            fallback_reason=f"postcheck_failed:{retry_reason}",
        )

    def _extractive_fallback(
        self,
        normalized_query: str,
        pruned: list[SearchResult],
        retried: bool,
        fallback_reason: str,
    ) -> GenerationResult:
        answer, citations = build_extractive_answer(
            query=normalized_query,
            chunks=pruned,
            manifest_map=self._manifest_map,
        )
        return GenerationResult(
            answer=answer,
            generation_mode="extractive",
            citations=citations,
            model_used=None,
            prompt_version=PROMPT_VERSION,
            retried=retried,
            fallback_reason=fallback_reason,
        )
