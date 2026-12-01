"""Unit tests for core settings, logging, and fail-fast languages.yaml validation."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest
import yaml
from app.core.languages import (
    EXPECTED_LANGUAGE_CODES,
    REQUIRED_UI_STRING_KEYS,
    LanguageConfigError,
    load_language_registry,
)
from app.core.logging import JsonLogFormatter, reset_request_id, set_request_id
from app.core.settings import Settings

REBUILD_ROOT = Path(__file__).resolve().parents[3]


def test_settings_llm_configured_and_cors() -> None:
    s_mock = Settings(llm_provider="mock", gemini_api_key="dummy")
    assert s_mock.llm_configured is False

    s_gemini = Settings(llm_provider="gemini", gemini_api_key="test-key")
    assert s_gemini.llm_configured is True

    s_prod = Settings(app_env="production", cors_allow_origins="http://localhost:5173")
    assert s_prod.cors_origins_list == []


def test_repo_languages_yaml_is_valid() -> None:
    registry = load_language_registry(REBUILD_ROOT / "config" / "languages.yaml")
    assert tuple(registry.languages.keys()) == EXPECTED_LANGUAGE_CODES
    assert registry.languages["en"].status == "stable"
    assert registry.languages["or"].tts is not None
    assert registry.languages["or"].tts.provider == "gemini"
    assert registry.languages["or"].tts.code == "or"
    for entry in registry.languages.values():
        assert len(entry.example_questions) == 4
        assert len(entry.quick_topics) == 5
        for key in REQUIRED_UI_STRING_KEYS:
            assert entry.ui_strings[key].strip() != ""


def test_languages_yaml_fails_fast_on_invalid_config(tmp_path: Path) -> None:
    missing_path = tmp_path / "missing.yaml"
    with pytest.raises(LanguageConfigError):
        load_language_registry(missing_path)

    cfg_text = (REBUILD_ROOT / "config" / "languages.yaml").read_text(encoding="utf-8")
    valid_raw = yaml.safe_load(cfg_text)
    broken_missing_lang = {
        "version": valid_raw["version"],
        "languages": {k: v for k, v in valid_raw["languages"].items() if k != "ta"},
    }
    bad_path = tmp_path / "bad_languages.yaml"
    bad_path.write_text(yaml.safe_dump(broken_missing_lang, allow_unicode=True), encoding="utf-8")
    with pytest.raises(LanguageConfigError):
        load_language_registry(bad_path)


def test_json_log_formatter_includes_request_id() -> None:
    formatter = JsonLogFormatter()
    token = set_request_id("req-12345")
    try:
        record = logging.LogRecord(
            name="app.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="hello",
            args=(),
            exc_info=None,
        )
        parsed = json.loads(formatter.format(record))
        assert parsed["request_id"] == "req-12345"
        assert parsed["message"] == "hello"
        assert parsed["level"] == "INFO"
    finally:
        reset_request_id(token)
