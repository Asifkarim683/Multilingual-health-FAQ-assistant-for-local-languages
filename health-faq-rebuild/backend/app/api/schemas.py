"""Pydantic v2 API request and response schemas matching docs/openapi.yaml."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

LanguageCode = Literal["en", "hi", "or", "bn", "te", "ta"]
AskLanguage = Literal["en", "hi", "or", "bn", "te", "ta", "auto"]
AskStatus = Literal["ok", "emergency", "refused_dosage", "refused_diagnosis", "out_of_scope"]
GenerationMode = Literal["llm", "extractive", "none"]
FeedbackRating = Literal["up", "down"]
FeedbackReason = Literal["wrong", "unclear", "unsafe", "wrong_language", "other"]


def _strip_control_chars(raw: Any) -> Any:
    if not isinstance(raw, str):
        return raw
    cleaned = "".join(
        ch for ch in raw if ch in ("\n", "\r", "\t") or (ord(ch) >= 32 and ord(ch) != 127)
    )
    return " ".join(cleaned.split()).strip()


class HealthResponse(BaseModel):
    """Response schema for GET /api/health."""

    status: Literal["ok", "degraded"]
    version: str
    knowledge_base_version: str
    total_chunks: int
    supported_languages: list[LanguageCode]
    llm_configured: bool


class QuickTopic(BaseModel):
    """Quick topic chip item in LanguageInfo."""

    label: str
    question: str


class LanguageInfo(BaseModel):
    """Language metadata and localized UI strings for GET /api/languages."""

    code: LanguageCode
    name: str
    native_name: str
    script: str
    font: str
    status: Literal["stable", "experimental"]
    speech_recognition_locale: str
    tts_available: bool
    example_questions: list[str] = Field(min_length=4, max_length=4)
    quick_topics: list[QuickTopic]
    ui_strings: dict[str, str]
    disclaimer: str


class AskRequest(BaseModel):
    """Request schema for POST /api/ask matching openapi.yaml."""

    question: str = Field(min_length=2, max_length=1000)
    language: AskLanguage = "auto"

    @field_validator("question", mode="before")
    @classmethod
    def sanitize_question(cls, value: Any) -> Any:
        return _strip_control_chars(value)


class Citation(BaseModel):
    """Source citation matched by [n] markers in AskResponse."""

    id: int = Field(ge=1)
    title: str
    authority: str
    section: str | None = None
    url: str


class AskResponse(BaseModel):
    """Response schema for POST /api/ask matching openapi.yaml."""

    request_id: str
    status: AskStatus
    generation_mode: GenerationMode
    answer: str
    language: LanguageCode
    citations: list[Citation]
    disclaimer: str
    is_experimental: bool
    corrected_query: str | None = None
    emergency_numbers: list[str] | None = None
    kb_version: str


class FeedbackRequest(BaseModel):
    """Request schema for POST /api/feedback."""

    request_id: uuid.UUID
    rating: FeedbackRating
    reason: FeedbackReason | None = None


class FeedbackResponse(BaseModel):
    """Response schema for POST /api/feedback."""

    status: Literal["stored", "updated"]


class SourceInfo(BaseModel):
    """Knowledge base provenance summary for GET /api/sources."""

    source_id: str
    title: str
    authority: str
    language: LanguageCode
    url: str
    retrieved_at: date
    review_status: Literal["pending", "reviewed", "rejected"]


class FeedbackCounts(BaseModel):
    """Aggregate thumbs up/down counts."""

    up: int
    down: int


class LatencyPercentiles(BaseModel):
    """Aggregate latency percentiles in milliseconds."""

    p50: int
    p95: int


class AdminStats(BaseModel):
    """Aggregate analytics schema for GET /api/admin/stats (no PII or request IDs)."""

    period_days: int
    total_requests: int
    by_status: dict[str, int]
    by_language: dict[str, int]
    fallback_rate: float = Field(ge=0.0, le=1.0)
    feedback: FeedbackCounts
    latency_ms: LatencyPercentiles
