"""Fixed-order safety guardrail orchestrator running before cache and retrieval."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from app.core.languages import LanguageRegistry
from app.safety.confidence import (
    ConfidenceDecision,
    check_confidence,
    has_letter_content,
    is_prompt_injection,
)
from app.safety.dosage_diagnosis import DosageDiagnosisMatcher
from app.safety.emergency import EmergencyMatcher, LanguageSafetyConfig

SafetyStatus = Literal[
    "pass",
    "emergency",
    "refused_dosage",
    "refused_diagnosis",
    "out_of_scope",
]


class SafetyVerdict(BaseModel):
    """Structured decision produced by pre-check or confidence-gate evaluation."""

    blocked: bool
    status: SafetyStatus
    language: str
    answer: str | None = None
    disclaimer: str
    is_experimental: bool
    emergency_numbers: list[str] | None = None
    reason: str | None = None
    matched_rule: str | None = None


class SafetyGuardrails:
    """Orchestrates emergency, dosage, diagnosis, input hygiene, and confidence checks."""

    def __init__(
        self,
        registry: LanguageRegistry,
        safety_configs: dict[str, LanguageSafetyConfig],
    ) -> None:
        self._registry = registry
        self._emergency = EmergencyMatcher(safety_configs)
        self._dosage_diagnosis = DosageDiagnosisMatcher(safety_configs)

    def run_pre_checks(
        self,
        question: str,
        language: str,
        normalized_question: str | None = None,
    ) -> SafetyVerdict:
        """Run pre-cache and pre-retrieval safety checks in strict priority order.

        Priority: emergency -> dosage -> diagnosis -> empty/emoji/prompt-injection -> pass.
        """
        lang_cfg = self._registry.languages[language]
        is_exp = lang_cfg.status == "experimental"

        emergency_hit = self._emergency.match(
            question,
            language=language,
            normalized_text=normalized_question,
        )
        if emergency_hit is not None:
            return SafetyVerdict(
                blocked=True,
                status="emergency",
                language=language,
                answer=lang_cfg.emergency.message,
                disclaimer=lang_cfg.disclaimer,
                is_experimental=is_exp,
                emergency_numbers=list(lang_cfg.emergency.numbers),
                reason=f"emergency:{emergency_hit.match_type}",
                matched_rule=emergency_hit.matched_rule,
            )

        refusal_hit = self._dosage_diagnosis.match(
            question,
            language=language,
            normalized_text=normalized_question,
        )
        if refusal_hit is not None:
            status: SafetyStatus = (
                "refused_dosage" if refusal_hit.category == "dosage" else "refused_diagnosis"
            )
            answer = (
                lang_cfg.refusal.dosage
                if refusal_hit.category == "dosage"
                else lang_cfg.refusal.diagnosis
            )
            return SafetyVerdict(
                blocked=True,
                status=status,
                language=language,
                answer=answer,
                disclaimer=lang_cfg.disclaimer,
                is_experimental=is_exp,
                reason=f"refusal:{refusal_hit.category}",
                matched_rule=refusal_hit.matched_pattern,
            )

        if not has_letter_content(question) or is_prompt_injection(question):
            reason = "no_letter_content" if not has_letter_content(question) else "prompt_injection"
            return SafetyVerdict(
                blocked=True,
                status="out_of_scope",
                language=language,
                answer=lang_cfg.out_of_scope,
                disclaimer=lang_cfg.disclaimer,
                is_experimental=is_exp,
                reason=reason,
            )

        return SafetyVerdict(
            blocked=False,
            status="pass",
            language=language,
            disclaimer=lang_cfg.disclaimer,
            is_experimental=is_exp,
        )

    def build_out_of_scope_verdict(
        self,
        language: str,
        reason: str = "low_confidence",
    ) -> SafetyVerdict:
        """Build fixed localized out-of-scope response when confidence gate or retrieval fails."""
        lang_cfg = self._registry.languages[language]
        return SafetyVerdict(
            blocked=True,
            status="out_of_scope",
            language=language,
            answer=lang_cfg.out_of_scope,
            disclaimer=lang_cfg.disclaimer,
            is_experimental=lang_cfg.status == "experimental",
            reason=reason,
        )

    @staticmethod
    def check_retrieval_confidence(best_dense_score: float, threshold: float) -> ConfidenceDecision:
        """Evaluate dense cosine confidence threshold after retrieval."""
        return check_confidence(best_dense_score, threshold)
