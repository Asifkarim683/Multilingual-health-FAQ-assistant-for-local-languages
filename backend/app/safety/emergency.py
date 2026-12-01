"""Emergency red-flag keyword and token-proximity matcher across supported languages."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from app.core.languages import EXPECTED_LANGUAGE_CODES


class SafetyConfigError(ValueError):
    """Raised when config/safety/*.yaml fails schema or startup validation."""


class ProximityPair(BaseModel):
    """Two keyword groups matched within a maximum intervening token gap."""

    a: list[str] = Field(min_length=1)
    b: list[str] = Field(min_length=1)
    max_gap: int = Field(default=4, ge=0, le=12)


class EmergencyRuleSet(BaseModel):
    """Emergency exact phrases and proximity pairs for a language."""

    exact_phrases: list[str] = Field(min_length=1)
    proximity_pairs: list[ProximityPair] = Field(default_factory=list)


class PatternRuleSet(BaseModel):
    """Regex rule patterns for dosage or diagnosis detection."""

    patterns: list[str] = Field(min_length=1)


class LanguageSafetyConfig(BaseModel):
    """Validated per-language safety rules loaded from config/safety/<lang>.yaml."""

    language: str
    review_status: str = "pending"
    reviewed_by: str | None = None
    emergency: EmergencyRuleSet
    dosage: PatternRuleSet
    diagnosis: PatternRuleSet


class EmergencyMatch(BaseModel):
    """Structured result describing which emergency rule fired."""

    matched: bool
    matched_language: str
    match_type: str
    matched_rule: str


def tokenize_for_safety(text: str) -> list[str]:
    """Split Unicode NFC text into lowercased word tokens (preserving combining marks)."""
    normalized = unicodedata.normalize("NFC", text or "").casefold()
    tokens: list[str] = []
    current: list[str] = []

    for ch in normalized:
        cat = unicodedata.category(ch)
        if cat[0] in ("L", "M", "N"):
            current.append(ch)
        elif current:
            tokens.append("".join(current))
            current = []

    if current:
        tokens.append("".join(current))
    return tokens


def _is_latin_token(token: str) -> bool:
    return all(ord(ch) < 128 for ch in token)


def _token_matches_term(token: str, term: str) -> bool:
    if token == term:
        return True
    if _is_latin_token(term) or len(term) < 4:
        return False
    return token.startswith(term) and len(token) - len(term) <= 4


def _match_proximity_pair(tokens: list[str], pair: ProximityPair) -> str | None:
    terms_a = [" ".join(tokenize_for_safety(t)) for t in pair.a]
    terms_b = [" ".join(tokenize_for_safety(t)) for t in pair.b]

    idx_a = [i for i, tok in enumerate(tokens) if any(_token_matches_term(tok, a) for a in terms_a)]
    if not idx_a:
        return None
    idx_b = [j for j, tok in enumerate(tokens) if any(_token_matches_term(tok, b) for b in terms_b)]
    if not idx_b:
        return None

    max_distance = pair.max_gap + 1
    for i in idx_a:
        for j in idx_b:
            if i != j and abs(i - j) <= max_distance:
                return f"{tokens[i]}...{tokens[j]}"
    return None


def load_safety_configs(safety_dir: Path) -> dict[str, LanguageSafetyConfig]:
    """Load and validate all config/safety/<lang>.yaml files at startup."""
    if not safety_dir.exists():
        raise SafetyConfigError(f"Safety config directory not found: {safety_dir}")

    configs: dict[str, LanguageSafetyConfig] = {}
    for code in EXPECTED_LANGUAGE_CODES:
        path = safety_dir / f"{code}.yaml"
        if not path.exists():
            raise SafetyConfigError(f"Missing safety config file for language '{code}': {path}")
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8"))
            cfg = LanguageSafetyConfig.model_validate(raw)
        except (yaml.YAMLError, ValueError) as exc:
            raise SafetyConfigError(f"Invalid safety config in {path}: {exc}") from exc
        if cfg.language != code:
            raise SafetyConfigError(
                f"Safety config {path} declares mismatched language '{cfg.language}'"
            )
        # Validate regex compilation upfront so startup fails fast on broken patterns.
        for pattern in cfg.dosage.patterns + cfg.diagnosis.patterns:
            try:
                re.compile(pattern, re.IGNORECASE | re.UNICODE)
            except re.error as exc:
                raise SafetyConfigError(f"Invalid regex in {path}: {pattern!r} ({exc})") from exc
        configs[code] = cfg
    return configs


def _candidate_languages(resolved_language: str, text: str) -> list[str]:
    ordered: list[str] = []
    for code in (resolved_language, "en", *EXPECTED_LANGUAGE_CODES):
        if code not in ordered:
            ordered.append(code)
    # Prefer resolved language + English first, and include others only if non-ASCII script present.
    if all(ord(ch) < 128 for ch in text):
        return [c for c in (resolved_language, "en") if c in EXPECTED_LANGUAGE_CODES]
    return ordered


class EmergencyMatcher:
    """Matches emergency symptoms via exact phrases and token-proximity pairs."""

    def __init__(self, safety_configs: dict[str, LanguageSafetyConfig]) -> None:
        self._configs = safety_configs

    def match(
        self,
        text: str,
        language: str,
        normalized_text: str | None = None,
    ) -> EmergencyMatch | None:
        """Return EmergencyMatch if raw or normalized text triggers any emergency rule."""
        candidates = [text]
        if normalized_text and normalized_text.strip() and normalized_text != text:
            candidates.append(normalized_text)

        langs = _candidate_languages(language, " ".join(candidates))
        for candidate in candidates:
            tokens = tokenize_for_safety(candidate)
            if not tokens:
                continue
            joined = f" {' '.join(tokens)} "
            for code in langs:
                cfg = self._configs.get(code)
                if cfg is None:
                    continue
                for phrase in cfg.emergency.exact_phrases:
                    phrase_joined = " ".join(tokenize_for_safety(phrase))
                    if phrase_joined and f" {phrase_joined} " in joined:
                        return EmergencyMatch(
                            matched=True,
                            matched_language=code,
                            match_type="exact_phrase",
                            matched_rule=phrase,
                        )
                for pair in cfg.emergency.proximity_pairs:
                    hit = _match_proximity_pair(tokens, pair)
                    if hit is not None:
                        return EmergencyMatch(
                            matched=True,
                            matched_language=code,
                            match_type="proximity",
                            matched_rule=hit,
                        )
        return None
