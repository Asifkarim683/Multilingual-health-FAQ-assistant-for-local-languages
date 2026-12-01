"""Language configuration loader and strict fail-fast validator for config/languages.yaml."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, field_validator

EXPECTED_LANGUAGE_CODES = ("en", "hi", "or", "bn", "te", "ta")

REQUIRED_UI_STRING_KEYS = (
    "app_title",
    "input_placeholder",
    "send",
    "clear",
    "mic_start",
    "mic_stop",
    "mic_blocked",
    "listen",
    "pause",
    "stop",
    "thumbs_up",
    "thumbs_down",
    "feedback_thanks",
    "loading",
    "loading_long",
    "retry",
    "error_network",
    "error_rate_limit",
    "error_server",
    "about_title",
    "about_body",
    "sources_title",
    "experimental_notice",
    "simplified_notice",
    "interpreted_as",
    "read_in",
    "call_112",
    "call_108",
)


class LanguageConfigError(ValueError):
    """Raised when config/languages.yaml is missing or fails schema validation."""


class QuickTopicConfig(BaseModel):
    """Quick topic chip entry."""

    label: str = Field(min_length=1)
    question: str = Field(min_length=2)


class TtsConfig(BaseModel):
    """TTS provider configuration for a language."""

    provider: str = Field(min_length=1)
    code: str = Field(min_length=1)


class EmergencyConfig(BaseModel):
    """Localized emergency alert message and numbers."""

    message: str = Field(min_length=5)
    numbers: list[str] = Field(min_length=1)


class RefusalConfig(BaseModel):
    """Localized dosage and diagnosis refusal templates."""

    dosage: str = Field(min_length=5)
    diagnosis: str = Field(min_length=5)


class LanguageEntry(BaseModel):
    """Validated language entry matching docs/schema.md section 3.4."""

    name: str = Field(min_length=1)
    native_name: str = Field(min_length=1)
    script: str = Field(min_length=1)
    font: str = Field(min_length=1)
    status: Literal["stable", "experimental"]
    speech_recognition_locale: str = Field(min_length=2)
    tts: TtsConfig | None = None
    disclaimer: str = Field(min_length=5)
    emergency: EmergencyConfig
    refusal: RefusalConfig
    out_of_scope: str = Field(min_length=5)
    emergency_keywords: list[str] = Field(min_length=1)
    example_questions: list[str] = Field(min_length=4, max_length=4)
    quick_topics: list[QuickTopicConfig] = Field(min_length=5, max_length=5)
    ui_strings: dict[str, str]

    @field_validator("emergency_keywords", "example_questions")
    @classmethod
    def check_non_empty_list_items(cls, items: list[str]) -> list[str]:
        if any(not item.strip() for item in items):
            raise ValueError("List entries must be non-empty strings.")
        return items

    @field_validator("ui_strings")
    @classmethod
    def check_required_ui_keys(cls, strings: dict[str, str]) -> dict[str, str]:
        for key in REQUIRED_UI_STRING_KEYS:
            value = strings.get(key)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"ui_strings missing or empty required key: {key}")
        return strings


class LanguageRegistry(BaseModel):
    """Root validated registry from config/languages.yaml."""

    version: str = Field(min_length=1)
    languages: dict[str, LanguageEntry]

    @field_validator("languages")
    @classmethod
    def check_expected_languages_present(
        cls, langs: dict[str, LanguageEntry]
    ) -> dict[str, LanguageEntry]:
        missing = [code for code in EXPECTED_LANGUAGE_CODES if code not in langs]
        if missing:
            raise ValueError(f"Missing required languages in config: {missing}")
        return langs


def load_language_registry(config_path: Path) -> LanguageRegistry:
    """Load and validate config/languages.yaml; raise LanguageConfigError on failure."""
    if not config_path.exists():
        raise LanguageConfigError(f"Language config not found at {config_path}")

    try:
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        return LanguageRegistry.model_validate(raw)
    except (yaml.YAMLError, ValueError) as exc:
        raise LanguageConfigError(f"Invalid languages.yaml configuration: {exc}") from exc


_SCRIPT_RANGES: tuple[tuple[int, int, str], ...] = (
    (0x0900, 0x097F, "hi"),  # Devanagari
    (0x0980, 0x09FF, "bn"),  # Bengali
    (0x0B00, 0x0B7F, "or"),  # Odia
    (0x0B80, 0x0BFF, "ta"),  # Tamil
    (0x0C00, 0x0C7F, "te"),  # Telugu
)


def detect_script_language(text: str) -> str:
    """Detect language code from dominant Unicode script block, defaulting to 'en'."""
    counts: dict[str, int] = {}
    for ch in text or "":
        cp = ord(ch)
        for start, end, code in _SCRIPT_RANGES:
            if start <= cp <= end:
                counts[code] = counts.get(code, 0) + 1
                break
    if not counts:
        return "en"
    return max(counts.items(), key=lambda item: item[1])[0]


def resolve_language(text: str, requested: str = "auto") -> str:
    """Resolve explicit language code or auto-detect from script."""
    if requested != "auto" and requested in EXPECTED_LANGUAGE_CODES:
        return requested
    return detect_script_language(text)
