"""Unicode-safe text cleaner preserving Indic scripts and dandas (। and ॥)."""

from __future__ import annotations

import re
import unicodedata

CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u200b\ufeff]")
DIVIDER_RE = re.compile(r"[-_]{3,}")
HORIZONTAL_SPACE_RE = re.compile(r"[ \t]+")
EXCESS_NEWLINES_RE = re.compile(r"\n{3,}")


def clean_health_text(text: str) -> str:
    """Normalize text to NFC, remove control chars/dividers, and preserve Indic punctuation."""
    if not text:
        return ""

    normalized = unicodedata.normalize("NFC", text)
    cleaned = CONTROL_CHARS_RE.sub(" ", normalized)
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = DIVIDER_RE.sub(" ", cleaned)

    lines = [
        HORIZONTAL_SPACE_RE.sub(" ", line).strip()
        for line in cleaned.split("\n")
    ]
    non_empty = [line for line in lines if line]
    result = "\n".join(non_empty)
    return EXCESS_NEWLINES_RE.sub("\n\n", result).strip()
