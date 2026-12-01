"""Full /api/ask pipeline: rate limit, language, safety, cache, retrieval, generation."""

from __future__ import annotations

import time
import uuid

from fastapi import APIRouter, Request

from app.api.schemas import AskRequest, AskResponse, LanguageCode
from app.core.cache import build_answer_cache_key
from app.core.languages import resolve_language
from app.core.rate_limit import resolve_client_ip
from app.db.repository import insert_query_log
from app.generation.prompt import PROMPT_VERSION
from app.retrieval.normalizer import normalize_query
from app.retrieval.store import best_dense_score

router = APIRouter(tags=["Public"])


def _resolve_uuid_request_id(request: Request) -> str:
    raw = getattr(request.state, "request_id", None)
    if isinstance(raw, str):
        try:
            return str(uuid.UUID(raw))
        except ValueError:
            pass
    return str(uuid.uuid4())


@router.post("/api/ask", response_model=AskResponse)
def ask_question(payload: AskRequest, request: Request) -> AskResponse:
    """Answer a health question through safety guardrails, hybrid retrieval, and grounded LLM."""
    started = time.perf_counter()
    state = request.app.state
    settings = state.settings
    registry = state.language_registry
    guardrails = state.safety_guardrails
    kb_version: str = state.kb_version

    client_ip = resolve_client_ip(request, settings.trust_proxy)
    state.rate_limiter.check("ask", client_ip, settings.ask_rate_limit_per_min)

    req_id = _resolve_uuid_request_id(request)
    lang_str = resolve_language(payload.question, payload.language)
    lang_code: LanguageCode = lang_str  # type: ignore[assignment]
    lang_cfg = registry.languages[lang_str]
    is_experimental = lang_cfg.status == "experimental"
    db_path = settings.resolve_path(settings.database_path)

    norm = normalize_query(payload.question)

    # Safety pre-check ALWAYS runs before answer cache and before retrieval.
    verdict = guardrails.run_pre_checks(
        question=payload.question,
        language=lang_str,
        normalized_question=norm.normalized,
    )
    if verdict.blocked:
        latency_ms = round((time.perf_counter() - started) * 1000)
        insert_query_log(
            db_path,
            request_id=req_id,
            language_requested=payload.language,
            language_resolved=lang_str,
            status=verdict.status,
            generation_mode="none",
            question_length=len(payload.question),
            citation_count=0,
            top_score=None,
            latency_ms=latency_ms,
            cache_hit=False,
            kb_version=kb_version,
        )
        return AskResponse(
            request_id=req_id,
            status=verdict.status,  # type: ignore[arg-type]
            generation_mode="none",
            answer=verdict.answer or lang_cfg.out_of_scope,
            language=lang_code,
            citations=[],
            disclaimer=verdict.disclaimer,
            is_experimental=is_experimental,
            corrected_query=norm.corrected_query,
            emergency_numbers=verdict.emergency_numbers,
            kb_version=kb_version,
        )

    cache_key = build_answer_cache_key(
        normalized_query=norm.normalized,
        language=lang_str,
        kb_version=kb_version,
        prompt_version=PROMPT_VERSION,
    )
    cached: AskResponse | None = state.answer_cache.get(cache_key)
    if cached is not None:
        latency_ms = round((time.perf_counter() - started) * 1000)
        response = cached.model_copy(
            update={
                "request_id": req_id,
                "corrected_query": norm.corrected_query,
            }
        )
        state.answer_text_store.set(req_id, (response.answer, lang_str))
        insert_query_log(
            db_path,
            request_id=req_id,
            language_requested=payload.language,
            language_resolved=lang_str,
            status=response.status,
            generation_mode=response.generation_mode,
            question_length=len(payload.question),
            citation_count=len(response.citations),
            top_score=None,
            latency_ms=latency_ms,
            cache_hit=True,
            kb_version=kb_version,
        )
        return response

    vector_store = state.vector_store
    results = (
        vector_store.search(
            payload.question,
            top_k=settings.top_k,
            lang_filter=lang_str,
            rrf_k=settings.rrf_k,
        )[0]
        if vector_store is not None
        else []
    )
    top_score = best_dense_score(results)
    decision = guardrails.check_retrieval_confidence(top_score, settings.confidence_threshold)

    if not decision.passed:
        latency_ms = round((time.perf_counter() - started) * 1000)
        oos = guardrails.build_out_of_scope_verdict(lang_str, reason="low_confidence")
        insert_query_log(
            db_path,
            request_id=req_id,
            language_requested=payload.language,
            language_resolved=lang_str,
            status="out_of_scope",
            generation_mode="none",
            question_length=len(payload.question),
            citation_count=0,
            top_score=top_score,
            latency_ms=latency_ms,
            cache_hit=False,
            kb_version=kb_version,
        )
        return AskResponse(
            request_id=req_id,
            status="out_of_scope",
            generation_mode="none",
            answer=oos.answer or lang_cfg.out_of_scope,
            language=lang_code,
            citations=[],
            disclaimer=oos.disclaimer,
            is_experimental=is_experimental,
            corrected_query=norm.corrected_query,
            kb_version=kb_version,
        )

    gen = state.generator.generate(
        question=payload.question,
        normalized_query=norm.normalized,
        target_language=lang_str,
        retrieved_chunks=results,
    )
    latency_ms = round((time.perf_counter() - started) * 1000)
    response = AskResponse(
        request_id=req_id,
        status="ok",
        generation_mode=gen.generation_mode,
        answer=gen.answer,
        language=lang_code,
        citations=gen.citations,
        disclaimer=lang_cfg.disclaimer,
        is_experimental=is_experimental,
        corrected_query=norm.corrected_query,
        kb_version=kb_version,
    )
    state.answer_cache.set(cache_key, response)
    state.answer_text_store.set(req_id, (response.answer, lang_str))
    insert_query_log(
        db_path,
        request_id=req_id,
        language_requested=payload.language,
        language_resolved=lang_str,
        status="ok",
        generation_mode=gen.generation_mode,
        question_length=len(payload.question),
        citation_count=len(gen.citations),
        top_score=top_score,
        latency_ms=latency_ms,
        cache_hit=False,
        kb_version=kb_version,
        llm_model=gen.model_used,
    )
    return response
