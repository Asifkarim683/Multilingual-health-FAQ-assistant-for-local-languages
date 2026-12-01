"""Configurable LLM providers with ordered model fallback chains and strict timeouts."""

from __future__ import annotations

import logging
import time
from typing import Any, Protocol

import httpx
from pydantic import BaseModel

from app.core.settings import Settings

logger = logging.getLogger("app.generation.llm")

_RETRYABLE_STATUS_CODES = frozenset({404, 408, 429, 500, 502, 503, 504})

_MOCK_TEMPLATES: dict[str, str] = {
    "en": (
        "Based on verified public health guidance, follow standard preventive care [1]."
        "\n\n## Key Points\n"
        "- Follow safe hydration and hygiene practices noted in the source [1]."
    ),
    "hi": (
        "सत्यापित जन स्वास्थ्य मार्गदर्शन के अनुसार बुनियादी सावधानियां अपनाएं [1]।"
        "\n\n## मुख्य बिंदु\n"
        "- स्रोत में बताए गए स्वच्छता और देखभाल के निर्देशों का पालन करें [1]।"
    ),
    "or": (
        "ସତ୍ୟାପିତ ଜନସ୍ୱାସ୍ଥ୍ୟ ସୂଚନା ଅନୁଯାୟୀ ମୌଳିକ ସତର୍କତା ଅବଲମ୍ବନ କରନ୍ତୁ [1]।"
        "\n\n## ମୁଖ୍ୟ ବିନ୍ଦୁ\n"
        "- ଉତ୍ସରେ ଦିଆଯାଇଥିବା ସ୍ୱଚ୍ଛତା ଓ ଯତ୍ନ ନିୟମ ପାଳନ କରନ୍ତୁ [1]।"
    ),
    "bn": (
        "যাচাইকৃত জনস্বাস্থ্য নির্দেশিকা অনুযায়ী প্রাথমিক সতর্কতা মেনে চলুন [1]।"
        "\n\n## মূল তথ্য\n"
        "- উৎসে উল্লিখিত পরিচ্ছন্নতা ও যত্নের নিয়ম অনুসরণ করুন [1]।"
    ),
    "te": (
        "ధృవీకరించబడిన ప్రజారోగ్య మార్గదర్శకాల ప్రకారం ప్రాథమిక జాగ్రత్తలు పాటించండి [1]।"
        "\n\n## ముఖ్య అంశాలు\n"
        "- మూలంలో పేర్కొన్న పరిశుభ్రత మరియు సంరక్షణ సూచనలను అనుసరించండి [1]।"
    ),
    "ta": (
        "சரிபார்க்கப்பட்ட பொது சுகாதார வழிகாட்டுதலின்படி அடிப்படை முன்னெச்சரிக்கைகளைப் பின்பற்றவும் [1]."
        "\n\n## முக்கிய குறிப்புகள்\n"
        "- ஆதாரத்தில் உள்ள சுகாதார மற்றும் பராமரிப்பு வழிமுறைகளைப் பின்பற்றவும் [1]."
    ),
}


class LLMError(RuntimeError):
    """Base error for LLM generation failures."""


class LLMConfigError(LLMError):
    """Raised when LLM provider credentials or model chain are missing."""


class LLMUnavailableError(LLMError):
    """Raised when every configured model in the fallback chain fails."""


class LLMResult(BaseModel):
    """Successful LLM generation output and metadata."""

    text: str
    model: str
    provider: str
    latency_ms: int


class LLMProvider(Protocol):
    """Provider interface consumed by the grounded generator."""

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        target_language: str = "en",
    ) -> LLMResult: ...


class MockLLMProvider:
    """Deterministic offline LLM provider for unit tests and CI environments."""

    def __init__(self, fail: bool = False) -> None:
        self._fail = fail

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        target_language: str = "en",
    ) -> LLMResult:
        if self._fail:
            raise LLMUnavailableError("Mock provider configured to simulate outage.")
        text = _MOCK_TEMPLATES.get(target_language, _MOCK_TEMPLATES["en"])
        return LLMResult(text=text, model="mock-local", provider="mock", latency_ms=1)


def _extract_gemini_text(payload: dict[str, Any]) -> str:
    candidates = payload.get("candidates") or []
    for candidate in candidates:
        parts = (candidate.get("content") or {}).get("parts") or []
        chunks = [str(part.get("text", "")) for part in parts if part.get("text")]
        joined = "".join(chunks).strip()
        if joined:
            return joined
    return ""


class GeminiLLMProvider:
    """Gemini REST API provider iterating across settings.llm_model_chain."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(
        self,
        api_key: str,
        models: list[str],
        temperature: float = 0.2,
        max_output_tokens: int = 1024,
        timeout_seconds: int = 20,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self._models = [m.strip() for m in models if m.strip()]
        self._temperature = temperature
        self._max_output_tokens = max_output_tokens
        self._timeout_seconds = timeout_seconds
        self._external_client = http_client

    def _call_model(self, client: httpx.Client, model: str, body: dict[str, Any]) -> str:
        url = f"{self.BASE_URL}/{model}:generateContent"
        resp = client.post(
            url,
            headers={"x-goog-api-key": self._api_key, "Content-Type": "application/json"},
            json=body,
            timeout=self._timeout_seconds,
        )
        if resp.status_code != 200:
            raise LLMUnavailableError(
                f"Gemini model {model} returned HTTP {resp.status_code}"
            )
        text = _extract_gemini_text(resp.json())
        if not text:
            raise LLMUnavailableError(f"Gemini model {model} returned empty text")
        return text

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        target_language: str = "en",
    ) -> LLMResult:
        if not self._api_key:
            raise LLMConfigError("GEMINI_API_KEY is required for GeminiLLMProvider.")
        if not self._models:
            raise LLMConfigError("LLM_MODEL (or fallback chain) must be configured.")

        body = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": self._temperature,
                "maxOutputTokens": self._max_output_tokens,
            },
        }

        errors: list[str] = []
        client = self._external_client or httpx.Client(timeout=self._timeout_seconds)
        try:
            for model in self._models:
                started = time.perf_counter()
                try:
                    text = self._call_model(client, model, body)
                    elapsed_ms = int((time.perf_counter() - started) * 1000)
                    return LLMResult(
                        text=text,
                        model=model,
                        provider="gemini",
                        latency_ms=elapsed_ms,
                    )
                except (LLMUnavailableError, httpx.TimeoutException, httpx.RequestError) as exc:
                    errors.append(f"{model}: {exc}")
                    logger.warning(
                        "llm_model_fallback",
                        extra={"extra_fields": {"model": model, "reason": str(exc)}},
                    )
        finally:
            if self._external_client is None:
                client.close()

        raise LLMUnavailableError(f"All configured Gemini models failed: {'; '.join(errors)}")


class OpenAICompatibleLLMProvider:
    """OpenAI-compatible /chat/completions provider with configurable model chain."""

    def __init__(
        self,
        api_key: str,
        base_url: str,
        models: list[str],
        temperature: float = 0.2,
        max_output_tokens: int = 1024,
        timeout_seconds: int = 20,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self._base_url = (base_url or "https://api.openai.com/v1").rstrip("/")
        self._models = [m.strip() for m in models if m.strip()]
        self._temperature = temperature
        self._max_output_tokens = max_output_tokens
        self._timeout_seconds = timeout_seconds
        self._external_client = http_client

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        target_language: str = "en",
    ) -> LLMResult:
        if not self._api_key or not self._models:
            raise LLMConfigError("OPENAI_API_KEY and LLM_MODEL are required for OpenAI provider.")

        client = self._external_client or httpx.Client(timeout=self._timeout_seconds)
        errors: list[str] = []
        try:
            for model in self._models:
                started = time.perf_counter()
                try:
                    resp = client.post(
                        f"{self._base_url}/chat/completions",
                        headers={"Authorization": f"Bearer {self._api_key}"},
                        json={
                            "model": model,
                            "temperature": self._temperature,
                            "max_tokens": self._max_output_tokens,
                            "messages": [
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": user_prompt},
                            ],
                        },
                        timeout=self._timeout_seconds,
                    )
                    if resp.status_code in _RETRYABLE_STATUS_CODES or resp.status_code != 200:
                        raise LLMUnavailableError(
                            f"OpenAI model {model} returned HTTP {resp.status_code}"
                        )
                    choices = resp.json().get("choices") or []
                    msg = (choices[0].get("message") or {}) if choices else {}
                    text = str(msg.get("content") or "").strip()
                    if not text:
                        raise LLMUnavailableError(f"OpenAI model {model} returned empty content")
                    elapsed_ms = int((time.perf_counter() - started) * 1000)
                    return LLMResult(
                        text=text,
                        model=model,
                        provider="openai",
                        latency_ms=elapsed_ms,
                    )
                except (LLMUnavailableError, httpx.TimeoutException, httpx.RequestError) as exc:
                    errors.append(f"{model}: {exc}")
        finally:
            if self._external_client is None:
                client.close()

        raise LLMUnavailableError(f"All configured OpenAI models failed: {'; '.join(errors)}")


def create_llm_provider(
    settings: Settings,
    http_client: httpx.Client | None = None,
) -> LLMProvider:
    """Instantiate configured LLMProvider from Settings without hardcoding model names."""
    provider = settings.llm_provider.strip().lower()
    if provider == "mock":
        return MockLLMProvider()
    if provider == "openai":
        return OpenAICompatibleLLMProvider(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
            models=settings.llm_model_chain,
            temperature=settings.llm_temperature,
            max_output_tokens=settings.llm_max_output_tokens,
            timeout_seconds=settings.llm_timeout_seconds,
            http_client=http_client,
        )
    if provider == "gemini" or settings.gemini_api_key.strip():
        return GeminiLLMProvider(
            api_key=settings.gemini_api_key,
            models=settings.llm_model_chain,
            temperature=settings.llm_temperature,
            max_output_tokens=settings.llm_max_output_tokens,
            timeout_seconds=settings.llm_timeout_seconds,
            http_client=http_client,
        )
    return MockLLMProvider(fail=True)
