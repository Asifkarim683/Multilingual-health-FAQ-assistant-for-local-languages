"""Dosage-request and personal-diagnosis pattern matcher across supported languages."""

from __future__ import annotations

import re
import unicodedata

from pydantic import BaseModel

from app.safety.emergency import LanguageSafetyConfig, _candidate_languages


class RefusalMatch(BaseModel):
    """Structured result when a query requests dosage/prescription or diagnosis."""

    category: str
    matched_language: str
    matched_pattern: str


_PatternList = list[tuple[str, re.Pattern[str]]]


class DosageDiagnosisMatcher:
    """Matches medication dosage and personal diagnosis queries against regex rules."""

    def __init__(self, safety_configs: dict[str, LanguageSafetyConfig]) -> None:
        self._compiled: dict[str, tuple[_PatternList, _PatternList]] = {}
        flags = re.IGNORECASE | re.UNICODE
        for code, cfg in safety_configs.items():
            dosage_res = [(p, re.compile(p, flags)) for p in cfg.dosage.patterns]
            diagnosis_res = [(p, re.compile(p, flags)) for p in cfg.diagnosis.patterns]
            self._compiled[code] = (dosage_res, diagnosis_res)

    def match(
        self,
        text: str,
        language: str,
        normalized_text: str | None = None,
    ) -> RefusalMatch | None:
        """Check dosage first, then diagnosis, returning the first match if any."""
        candidates = [unicodedata.normalize("NFC", text or "").strip()]
        if normalized_text and normalized_text.strip():
            norm_nfc = unicodedata.normalize("NFC", normalized_text).strip()
            if norm_nfc not in candidates:
                candidates.append(norm_nfc)

        langs = _candidate_languages(language, " ".join(candidates))
        for category_idx, category_name in ((0, "dosage"), (1, "diagnosis")):
            for candidate in candidates:
                for code in langs:
                    pair = self._compiled.get(code)
                    if pair is None:
                        continue
                    for raw_pattern, compiled in pair[category_idx]:
                        if compiled.search(candidate):
                            return RefusalMatch(
                                category=category_name,
                                matched_language=code,
                                matched_pattern=raw_pattern,
                            )
        return None
