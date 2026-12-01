"""Unit tests for Phase 6 grounded generation: prompt, LLM fallback chain, verify, extractive."""

from __future__ import annotations

import json
from datetime import date

import httpx
import pytest
from app.core.settings import Settings
from app.generation.extractive import build_extractive_answer
from app.generation.generator import GroundedGenerator
from app.generation.llm import (
    GeminiLLMProvider,
    LLMConfigError,
    LLMResult,
    LLMUnavailableError,
    MockLLMProvider,
    create_llm_provider,
)
from app.generation.prompt import PROMPT_VERSION, build_prompts
from app.generation.verify import verify_generated_answer
from app.ingestion.manifest import ManifestEntry
from app.retrieval.store import SearchResult


def _sample_manifest() -> dict[str, ManifestEntry]:
    sha = "sha256:" + "a" * 64
    return {
        "who-dengue-en-001": ManifestEntry(
            source_id="who-dengue-en-001",
            title="Dengue and severe dengue",
            authority="WHO",
            url="https://www.who.int/news-room/fact-sheets/detail/dengue-and-severe-dengue",
            language="en",
            topic="vector_borne",
            retrieved_at=date(2026, 12, 1),
            content_hash=sha,
            license_note="WHO public guidance",
            origin="original",
            review_status="pending",
        ),
        "who-ors-en-001": ManifestEntry(
            source_id="who-ors-en-001",
            title="Diarrhoeal disease",
            authority="WHO",
            url="https://www.who.int/news-room/fact-sheets/detail/diarrhoeal-disease",
            language="en",
            topic="diarrhoea_ors",
            retrieved_at=date(2026, 12, 1),
            content_hash=sha,
            license_note="WHO public guidance",
            origin="original",
            review_status="pending",
        ),
    }


def _sample_chunks() -> list[SearchResult]:
    return [
        SearchResult(
            chunk_id="who-dengue-en-001#000",
            source_id="who-dengue-en-001",
            language="en",
            topic="vector_borne",
            section="Symptoms",
            text=(
                "Dengue symptoms usually include high fever, severe headache, "
                "pain behind the eyes, and muscle or joint pains."
            ),
            dense_score=0.58,
            sparse_score=3.2,
            rrf_score=0.032,
            rank=1,
        ),
        SearchResult(
            chunk_id="who-dengue-en-001#001",
            source_id="who-dengue-en-001",
            language="en",
            topic="vector_borne",
            section="Warning signs",
            text=(
                "Warning signs of severe dengue include severe abdominal pain, "
                "persistent vomiting, rapid breathing, and bleeding gums."
            ),
            dense_score=0.52,
            sparse_score=2.5,
            rrf_score=0.029,
            rank=2,
        ),
        SearchResult(
            chunk_id="who-dengue-en-001#002",
            source_id="who-dengue-en-001",
            language="en",
            topic="vector_borne",
            section="Prevention",
            text=(
                "Eliminate standing water where mosquitoes breed and use "
                "mosquito nets or repellents."
            ),
            dense_score=0.45,
            sparse_score=1.8,
            rrf_score=0.025,
            rank=3,
        ),
        SearchResult(
            chunk_id="who-ors-en-001#000",
            source_id="who-ors-en-001",
            language="en",
            topic="diarrhoea_ors",
            section="Hydration",
            text="Oral rehydration solution prevents dehydration during acute watery diarrhoea.",
            dense_score=0.20,
            sparse_score=0.1,
            rrf_score=0.011,
            rank=4,
        ),
    ]


def test_prompt_builder_formats_passages_and_retry_hint() -> None:
    manifest = _sample_manifest()
    chunks = _sample_chunks()[:2]
    sys_prompt, user_prompt = build_prompts(
        question="What are dengue symptoms?",
        target_language="hi",
        chunks=chunks,
        manifest_map=manifest,
        retry_reason="wrong_language_script",
    )
    assert PROMPT_VERSION
    assert "ONLY from the numbered passages" in sys_prompt
    assert "Hindi" in user_prompt
    assert "[1] Source: Dengue and severe dengue (WHO | Section: Symptoms)" in user_prompt
    assert "[2] Source: Dengue and severe dengue (WHO | Section: Warning signs)" in user_prompt
    assert "wrong_language_script" in user_prompt


def test_gemini_provider_model_chain_fallback_and_config_errors() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        model_segment = request.url.path.split("/models/")[-1].split(":")[0]
        calls.append(model_segment)
        if model_segment == "m-rate-limited":
            return httpx.Response(429, json={"error": {"message": "quota exceeded"}})
        if model_segment == "m-timeout":
            raise httpx.ReadTimeout("simulated timeout", request=request)
        payload = {"candidates": [{"content": {"parts": [{"text": "Dengue causes fever [1]."}]}}]}
        return httpx.Response(200, json=payload)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = GeminiLLMProvider(
        api_key="test-key",
        models=["m-rate-limited", "m-timeout", "m-healthy"],
        http_client=client,
    )
    result = provider.generate("sys", "usr", target_language="en")
    assert calls == ["m-rate-limited", "m-timeout", "m-healthy"]
    assert result.model == "m-healthy"
    assert result.text == "Dengue causes fever [1]."

    failing_client = httpx.Client(
        transport=httpx.MockTransport(lambda _req: httpx.Response(503, json={"error": "down"}))
    )
    failing_provider = GeminiLLMProvider(
        api_key="test-key",
        models=["m1", "m2"],
        http_client=failing_client,
    )
    with pytest.raises(LLMUnavailableError):
        failing_provider.generate("sys", "usr")

    with pytest.raises(LLMConfigError):
        GeminiLLMProvider(api_key="test-key", models=[]).generate("sys", "usr")

    settings = Settings(
        llm_provider="gemini",
        gemini_api_key="k",
        llm_model="m1",
        llm_fallback_models="m2",
    )
    assert settings.llm_model_chain == ["m1", "m2"]
    assert isinstance(create_llm_provider(Settings(llm_provider="mock")), MockLLMProvider)


def test_verify_generated_answer_postchecks() -> None:
    assert verify_generated_answer("ok", "en", 2).reason == "empty_answer"
    assert verify_generated_answer("<script>alert(1)</script> [1]", "en", 2).reason == "raw_html"
    assert (
        verify_generated_answer("Dengue is spread by mosquitoes.", "en", 2).reason
        == "missing_citations"
    )
    assert (
        verify_generated_answer("Dengue is spread by mosquitoes [5].", "en", 2).reason
        == "invalid_citation_id"
    )
    assert (
        verify_generated_answer("Dengue fever is spread by mosquitoes [1].", "hi", 2).reason
        == "wrong_language_script"
    )

    valid_hi = verify_generated_answer(
        "WHO के अनुसार ORS और स्वच्छ पानी निर्जलीकरण रोकते हैं [1]।", "hi", 2
    )
    assert valid_hi.passed is True
    assert valid_hi.cited_ids == [1]


def test_generator_retry_on_wrong_language_and_extractive_fallback() -> None:
    manifest = _sample_manifest()
    chunks = _sample_chunks()

    class _ScriptedLLM:
        def __init__(self, responses: list[str]) -> None:
            self._responses = responses
            self.calls = 0

        def generate(
            self,
            system_prompt: str,
            user_prompt: str,
            target_language: str = "en",
        ) -> LLMResult:
            text = self._responses[min(self.calls, len(self._responses) - 1)]
            self.calls += 1
            return LLMResult(text=text, model="stub-llm", provider="mock", latency_ms=2)

    # Case 1 (R-09 retry succeeds): wrong language first, Hindi on second attempt.
    llm_retry_ok = _ScriptedLLM(
        [
            "Dengue causes high fever and headache [1].",
            "डेंगू के लक्षणों में तेज बुखार और सिरदर्द शामिल हैं [1]।",
        ]
    )
    gen_ok = GroundedGenerator(llm_retry_ok, manifest_map=manifest)
    out_ok = gen_ok.generate("डेंगू के लक्षण", "dengue symptoms", "hi", chunks)
    assert llm_retry_ok.calls == 2
    assert out_ok.generation_mode == "llm"
    assert out_ok.retried is True
    assert [c.id for c in out_ok.citations] == [1]

    # Case 2 (R-09 exhausts retry): wrong language twice -> falls back cleanly to extractive.
    llm_always_wrong = _ScriptedLLM(["English answer only [1].", "Still English only [1]."])
    gen_fb = GroundedGenerator(llm_always_wrong, manifest_map=manifest)
    out_fb = gen_fb.generate("डेंगू के लक्षण", "dengue symptoms", "hi", chunks)
    assert llm_always_wrong.calls == 2
    assert out_fb.generation_mode == "extractive"
    assert out_fb.citations
    assert "[1]" in out_fb.answer

    # Case 3 (R-08 provider outage): all models fail -> extractive cited answer.
    gen_outage = GroundedGenerator(MockLLMProvider(fail=True), manifest_map=manifest)
    out_outage = gen_outage.generate(
        "What are dengue warning signs?",
        "dengue warning signs",
        "en",
        chunks,
    )
    assert out_outage.generation_mode == "extractive"
    assert out_outage.fallback_reason == "provider_unavailable"
    assert out_outage.citations
    assert all(chunk_id in [c.id for c in out_outage.citations] for chunk_id in [1])


def test_extractive_answer_builds_grounded_citations() -> None:
    manifest = _sample_manifest()
    chunks = _sample_chunks()[:3]
    text, citations = build_extractive_answer(
        "dengue fever severe abdominal pain",
        chunks,
        manifest,
    )
    assert "[1]" in text or "[2]" in text
    assert len(citations) >= 1
    assert json.loads(citations[0].model_dump_json())["authority"] == "WHO"
