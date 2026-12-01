"""Query normaliser with NFC, typo correction, colloquial mapping, and short-topic expansion."""

from __future__ import annotations

import difflib
import re
import unicodedata

from pydantic import BaseModel

MEDICAL_VOCABULARY: frozenset[str] = frozenset(
    {
        "diarrhea",
        "diarrhoea",
        "dehydration",
        "rehydration",
        "ors",
        "vomiting",
        "nausea",
        "fever",
        "dengue",
        "malaria",
        "typhoid",
        "cholera",
        "tuberculosis",
        "hypertension",
        "hypotension",
        "diabetes",
        "glucose",
        "insulin",
        "influenza",
        "respiratory",
        "cough",
        "headache",
        "vaccine",
        "vaccines",
        "vaccination",
        "immunization",
        "immunisation",
        "pregnancy",
        "antenatal",
        "postnatal",
        "maternal",
        "infant",
        "newborn",
        "anemia",
        "anaemia",
        "malnutrition",
        "nutrition",
        "platelets",
        "stools",
        "fluids",
        "electrolytes",
        "zinc",
        "mosquito",
        "infection",
        "pressure",
        "symptoms",
        "prevention",
        "treatment",
        "causes",
        "guidelines",
        "paracetamol",
        "convulsion",
        "seizure",
        "unconscious",
        "breathing",
        "bleeding",
        "poisoning",
        "choking",
        "suicide",
        "paralysis",
    }
)

ENGLISH_STOPWORDS: frozenset[str] = frozenset(
    {
        "what",
        "when",
        "where",
        "which",
        "with",
        "from",
        "that",
        "this",
        "have",
        "does",
        "will",
        "should",
        "about",
        "help",
        "much",
        "many",
        "tell",
        "show",
        "give",
        "some",
        "any",
        "are",
        "the",
        "for",
        "and",
        "can",
        "how",
        "why",
        "who",
        "whom",
    }
)

SHORT_TOPIC_EXPANSIONS: dict[str, str] = {
    "diarrhea": "diarrhea causes symptoms dehydration and ORS treatment",
    "diarrhoea": "diarrhoea causes symptoms dehydration and ORS treatment",
    "ors": "ORS oral rehydration solution zinc therapy for diarrhoea",
    "dengue": "dengue fever symptoms prevention warning signs and mosquito control",
    "malaria": "malaria fever symptoms prevention and mosquito vector control",
    "diabetes": "diabetes blood glucose symptoms diet and lifestyle management",
    "hypertension": "hypertension high blood pressure lifestyle and salt reduction",
    "bp": "high blood pressure hypertension lifestyle and management",
    "high bp": "high blood pressure hypertension lifestyle and management",
    "fever": "seasonal influenza fever symptoms warning signs and self care",
    "vaccine": "immunization coverage vaccines schedule for infants and children",
    "vaccines": "immunization coverage vaccines schedule for infants and children",
    "immunization": "immunization schedule for infants and pregnant women",
    "immunisation": "immunisation schedule for infants and pregnant women",
    "pregnancy": "maternal health antenatal care nutrition and danger signs",
    "anemia": "anaemia iron deficiency nutrition and supplementation guidance",
    "anaemia": "anaemia iron deficiency nutrition and supplementation guidance",
}

COLLOQUIAL_EXPANSIONS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bloose\s+motions?\b", re.IGNORECASE), "diarrhoea dehydration loose motions"),
    (re.compile(r"\bwatery\s+stools?\b", re.IGNORECASE), "diarrhoea dehydration watery stools"),
    (re.compile(r"\bdast\b", re.IGNORECASE), "diarrhoea dehydration"),
    (re.compile(r"\bpet\s+kharab\b", re.IGNORECASE), "diarrhoea gastrointestinal"),
    (re.compile(r"\bors\b", re.IGNORECASE), "ORS oral rehydration solution"),
    (re.compile(r"\bo\.r\.s\b", re.IGNORECASE), "ORS oral rehydration solution"),
    (re.compile(r"\bulti\b", re.IGNORECASE), "vomiting nausea"),
    (re.compile(r"\bbukhar\b", re.IGNORECASE), "fever influenza"),
    (re.compile(r"\bjwar[a]?\b", re.IGNORECASE), "fever"),
    (re.compile(r"\bmachhar\b", re.IGNORECASE), "mosquito dengue malaria"),
    (re.compile(r"\bsugar\s+(?:disease|problem|ki\s+bimari)\b", re.IGNORECASE), "diabetes glucose"),
    (re.compile(r"\bmadhumeh\b", re.IGNORECASE), "diabetes blood sugar"),
    (re.compile(r"\bhigh\s+bp\b", re.IGNORECASE), "hypertension high blood pressure"),
    (re.compile(r"\bhi\s+bp\b", re.IGNORECASE), "hypertension high blood pressure"),
    (re.compile(r"\bbp\b", re.IGNORECASE), "blood pressure hypertension"),
    (re.compile(r"\btikakaran\b", re.IGNORECASE), "immunisation vaccine schedule"),
    (re.compile(r"\bteeka\b", re.IGNORECASE), "vaccine immunisation"),
    (re.compile(r"\bkhoon\s+ki\s+kami\b", re.IGNORECASE), "anaemia iron deficiency"),
    (re.compile(r"\bgarbhavastha\b", re.IGNORECASE), "pregnancy maternal antenatal care"),
]


class NormalizationResult(BaseModel):
    """Stores both original and normalised query forms."""

    original: str
    normalized: str
    corrected_query: str | None = None


def _correct_latin_token(token: str) -> str:
    stripped = re.sub(r"[^a-zA-Z]", "", token).lower()
    if len(stripped) < 4 or stripped in ENGLISH_STOPWORDS or stripped in MEDICAL_VOCABULARY:
        return token
    matches = difflib.get_close_matches(stripped, MEDICAL_VOCABULARY, n=1, cutoff=0.68)
    return matches[0] if matches else token


def normalize_query(query: str) -> NormalizationResult:
    """Apply NFC, fuzzy typo correction, colloquial expansion, and short-topic enrichment."""
    original = unicodedata.normalize("NFC", query or "").strip()
    if not original:
        return NormalizationResult(original="", normalized="", corrected_query=None)

    tokens = original.split()
    corrected_tokens: list[str] = []
    typo_fixed = False

    for token in tokens:
        fixed = _correct_latin_token(token)
        if fixed.lower() != token.lower():
            typo_fixed = True
        corrected_tokens.append(fixed)

    corrected_text = " ".join(corrected_tokens)
    expanded = corrected_text
    for pattern, replacement in COLLOQUIAL_EXPANSIONS:
        expanded = pattern.sub(replacement, expanded)

    expanded = re.sub(r"\s+", " ", expanded).strip()
    lowered = expanded.lower()
    if lowered in SHORT_TOPIC_EXPANSIONS:
        expanded = SHORT_TOPIC_EXPANSIONS[lowered]

    return NormalizationResult(
        original=original,
        normalized=expanded or original,
        corrected_query=corrected_text if typo_fixed else None,
    )
