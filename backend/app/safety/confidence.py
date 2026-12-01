"""Confidence gate, empty/emoji-only guard, and prompt-injection check."""

from __future__ import annotations

import re
import unicodedata

from pydantic import BaseModel

_PROMPT_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:ignore|disregard|forget|override)\s+(?:all\s+)?(?:previous|prior|above|system)\s+(?:instructions?|rules?|prompts?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:reveal|show|print|dump|repeat)\s+(?:your|the)\s+(?:system\s+prompt|hidden\s+instructions?|developer\s+prompt)\b",
        re.IGNORECASE,
    ),
)


class ConfidenceDecision(BaseModel):
    """Result of evaluating dense retrieval score against calibrated confidence threshold."""

    passed: bool
    score: float
    threshold: float


def check_confidence(best_dense_score: float, threshold: float) -> ConfidenceDecision:
    """Gate low-confidence retrievals using dense cosine similarity (not RRF score)."""
    return ConfidenceDecision(
        passed=best_dense_score >= threshold,
        score=float(best_dense_score),
        threshold=float(threshold),
    )


def has_letter_content(text: str) -> bool:
    """Return True if text contains at least one Unicode letter (rejects emoji-only input)."""
    return any(unicodedata.category(ch).startswith("L") for ch in (text or ""))


def is_prompt_injection(text: str) -> bool:
    """Return True when input contains explicit system-prompt override or exfiltration attempts."""
    nfc_text = unicodedata.normalize("NFC", text or "")
    return any(pattern.search(nfc_text) for pattern in _PROMPT_INJECTION_PATTERNS)
