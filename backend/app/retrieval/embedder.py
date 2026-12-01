"""Embedding provider interface with hosted (Gemini REST) and local (TF-IDF) backends."""

from __future__ import annotations

import pickle
import re
import time
from abc import ABC, abstractmethod
from pathlib import Path

import httpx
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from app.core.settings import Settings

CROSS_LINGUAL_CONCEPTS: dict[str, tuple[str, ...]] = {
    "vector_borne": (
        "dengue", "malaria", "aedes", "mosquito", "mosquitoes", "डेंगू", "मलेरिया", "मच्छर",
        "ଡେଙ୍ଗୁ", "ମ୍ୟାଲେରିଆ", "ମଶା", "ডেঙ্গু", "ম্যালেরিয়া", "মশা", "డెంగ్యూ", "మలేరియా",
        "దోమ", "దోమల", "டெங்கு", "மலேரியா", "கொசு", "கொசுக்", "கொசுக்கள்",
    ),
    "diarrhoea_ors": (
        "diarrhea", "diarrhoea", "dehydration", "ors", "oral rehydration", "zinc",
        "drinking water", "safe water", "waterborne",
        "दस्त", "ओआरएस", "निर्जलीकरण", "जिंक", "ଝାଡ଼ା", "ଓଆରଏସ୍", "ଜଳକ୍ଷୟ",
        "ডায়রিয়া", "ওআরএস", "পানিশূন্যতা", "అతిసారం", "విరేచనాలు", "నిర్జలీకరణం",
        "வயிற்றுப்போக்கு", "நீரிழப்பு", "துத்தநாகம்",
    ),
    "diabetes": (
        "diabetes", "glucose", "insulin", "blood sugar", "डायबिटीज", "मधुमेह", "शुगर",
        "ଡାଇବେଟିସ୍", "ମଧୁମେହ", "ডায়াবেটিস", "মধুমেহ", "డయాబెటిస్", "మధుమేహం",
        "சர்க்கரை", "சர்க்கரை நோய்", "நீரிழிவு", "டயாபடீஸ்",
    ),
    "hypertension": (
        "hypertension", "blood pressure", "salt", "ब्लड प्रेशर", "रक्तचाप", "उच्च रक्तचाप",
        "ରକ୍ତଚାପ", "ଲୁଣ", "উচ্চ রক্তচাপ", "নুন", "రక్తపోటు", "ఉప్పు",
        "இரத்த அழுத்தம்", "உப்பு",
    ),
    "immunisation": (
        "vaccine", "vaccines", "immunization", "immunisation", "polio", "bcg",
        "टीका", "टीकाकरण", "पोलियो", "ଟିକା", "ଟୀକାକରଣ", "ପୋଲିଓ",
        "টিকা", "টিকাদান", "టీకా", "టీకాలు", "தடுப்பூசி", "தடுப்பூசிகள்",
    ),
    "maternal_care": (
        "maternal", "pregnancy", "pregnant", "antenatal", "गर्भावस्था", "गर्भवती", "प्रसव",
        "ଗର୍ଭାବସ୍ଥା", "ଗର୍ଭବତୀ", "গর্ভাবস্থা", "গর্ভবতী", "గర్భధారణ", "గర్భిణీ",
        "கர்ப்ப", "கர்ப்பம்", "கர்ப்பிணி",
    ),
    "nutrition_anaemia": (
        "anaemia", "anemia", "iron", "hemoglobin", "nutrition", "आयरन", "हीमोग्लोबिन",
        "खून की कमी", "ରକ୍ତହୀନତା", "ଲୌହ", "ଶାଗ", "রক্তাল্পতা", "অ্যানিমিয়া", "আয়রন",
        "రక్తహీనత", "ఐరన్", "இரத்த சோகை", "ரத்த சோகை", "இரும்புச்சத்து",
    ),
    "fever_flu": (
        "influenza", "flu", "seasonal", "cough", "cold", "बुखार", "फ्लू", "खांसी",
        "ଜ୍ୱର", "ଥଣ୍ଡା", "କାଶ", "ফ্লু", "জ্বর", "জలుబు", "జ్వరం", "వడదెబ్బ",
        "காய்ச்சல்", "இருமல்",
    ),
    "tuberculosis": (
        "tuberculosis", "tb", "sputum", "lungs", "cough", "dots",
        "टीबी", "तपेदिक", "यक्ष्मा", "ଯକ୍ଷ୍ମା", "ଟିବି", "ଶୁଖିଲା କାଶ",
        "যক্ষ্মা", "টিবি", "క్షయ", "టీబీ", "காசநோய்", "டிபி",
    ),
    "asthma": (
        "asthma", "inhaler", "wheezing", "airways", "bronchial",
        "दमा", "अस्थमा", "ଶ୍ୱାସ", "ହাঁপানি", "শ্বাসকষ্ট", "ఆస్తమా", "ஆஸ்துமா",
    ),
    "rabies": (
        "rabies", "dog bite", "animal bite", "saliva", "bite wound",
        "रेबीज", "कुत्ते के काटने", "ଜଳାତଙ୍କ", "କୁକୁର କାମୁଡ଼ା", "ଜলাতঙ্ক", "কুকুর কামড়",
        "రేబిస్", "కుక్క కాటు", "ரேபிஸ்", "நாய் கடி",
    ),
    "snakebite": (
        "snakebite", "snake bite", "venom", "antivenom", "snake",
        "सांप के काटने", "सर्पदंश", "ସାପ କାମୁଡ଼ା", "সাপ কামড়", "పాము కాటు", "பாம்பு கடி",
    ),
    "typhoid": (
        "typhoid", "salmonella", "enteric fever", "typhoid fever",
        "टाइफाइड", "मियादी बुखार", "ଟାଇଫଏଡ୍", "টাইফয়েড", "టైఫాయిడ్", "டைபாய்டு",
    ),
    "hepatitis_a": (
        "hepatitis", "hepatitis a", "jaundice", "liver", "yellow eyes",
        "हेपेटाइटिस", "पीलिया", "ଜଣ୍ଡିସ୍", "ହେପାଟାଇଟିସ୍", "କାମଳ",
        "হেপাটাইটিস", "জন্ডিস", "హెపటైటిస్", "కామెర్లు", "ஹெபடைடிஸ்", "மஞ்சள் காமாலை",
    ),
    "heat_illness": (
        "heat", "heatwave", "heatstroke", "sunstroke", "heat exhaustion", "cooling",
        "लू", "हीटवेव", "गर्मी", "हीटस्ट्रोक", "ଅଂଶୁଘାତ", "ଗ୍ରୀଷ୍ମ ପ୍ରବାହ", "ଖରା",
        "তাপপ্রবাহ", "হিটস্ট্রোক", "వడదెబ్బ", "వేడి", "வெயில்", "வெப்ப அலை", "வெப்பவாதம்",
    ),
    "mental_health": (
        "depression", "mental health", "anxiety", "stress", "sadness", "psychosocial",
        "अवसाद", "डिप्रेशन", "मानसिक स्वास्थ्य", "तनाव", "ଉଦାସୀନତା", "ମାନସିକ ସ୍ୱାସ୍ଥ୍ୟ", "ଚାପ",
        "বিষণ্ণতা", "মানসিক স্বাস্থ্য", "డిప్రెషన్", "మానసిక ఆరోగ్యం",
        "மன அழுத்தம்", "மனநலம்", "மனச்சோர்வு",
    ),
}


def _build_concept_matchers() -> list[tuple[str, re.Pattern[str] | None, tuple[str, ...], str]]:
    matchers: list[tuple[str, re.Pattern[str] | None, tuple[str, ...], str]] = []
    for concept, terms in CROSS_LINGUAL_CONCEPTS.items():
        ascii_terms = [re.escape(t) for t in terms if t.isascii()]
        non_ascii_terms = tuple(t for t in terms if not t.isascii())
        ascii_re = re.compile(rf"\b(?:{'|'.join(ascii_terms)})\b") if ascii_terms else None
        expansion = f"{concept} " + " ".join(terms[:8])
        matchers.append((concept, ascii_re, non_ascii_terms, expansion))
    return matchers


_CONCEPT_MATCHERS = _build_concept_matchers()


def expand_cross_lingual_tokens(text: str) -> str:
    """Append concept tokens when multilingual health keywords appear in text."""
    lowered = text.lower()
    additions: list[str] = []
    for _concept, ascii_re, non_ascii_terms, expansion in _CONCEPT_MATCHERS:
        matched = (ascii_re is not None and ascii_re.search(lowered) is not None) or any(
            term in lowered for term in non_ascii_terms
        )
        if matched:
            additions.append(expansion)
    return f"{text} {' '.join(additions)}" if additions else text


class EmbeddingError(RuntimeError):
    """Raised when an embedding provider fails or is misconfigured."""


class EmbeddingProvider(ABC):
    """Abstract base interface for corpus and query vectorization."""

    provider_name: str
    model_name: str

    def fit(self, texts: list[str]) -> None:
        """Fit local vocabulary state if required by the provider."""

    @abstractmethod
    def embed_texts(self, texts: list[str]) -> np.ndarray:
        """Return L2-normalized float32 matrix of shape (len(texts), dim)."""

    def embed_query(self, query: str) -> np.ndarray:
        """Return L2-normalized float32 vector for a single query."""
        return self.embed_texts([query])[0]

    def save(self, index_dir: Path) -> None:
        """Persist optional provider artifacts into index_dir."""

    def load(self, index_dir: Path) -> None:
        """Load persisted provider artifacts from index_dir."""


class LocalTfidfEmbedder(EmbeddingProvider):
    """Lightweight subword character n-gram embedder for offline CI and low-RAM hosts."""

    provider_name = "local"

    def __init__(self, model_name: str = "char-wb-tfidf-3-5") -> None:
        self.model_name = model_name
        self.vectorizer: TfidfVectorizer | None = None

    def fit(self, texts: list[str]) -> None:
        if not texts:
            raise EmbeddingError("Cannot fit LocalTfidfEmbedder on an empty corpus.")
        enriched = [expand_cross_lingual_tokens(text) for text in texts]
        self.vectorizer = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(3, 5),
            min_df=1,
            sublinear_tf=True,
        )
        self.vectorizer.fit(enriched)

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, 0), dtype=np.float32)
        if self.vectorizer is None:
            self.fit(texts)
        assert self.vectorizer is not None
        enriched = [expand_cross_lingual_tokens(text) for text in texts]
        sparse = self.vectorizer.transform(enriched)
        dense = sparse.toarray().astype(np.float32)
        return normalize(dense).astype(np.float32)

    def save(self, index_dir: Path) -> None:
        if self.vectorizer is None:
            return
        index_dir.mkdir(parents=True, exist_ok=True)
        out_path = index_dir / "local_embedder.pkl"
        with out_path.open("wb") as handle:
            pickle.dump(self.vectorizer, handle)

    def load(self, index_dir: Path) -> None:
        in_path = index_dir / "local_embedder.pkl"
        if not in_path.exists():
            raise FileNotFoundError(f"Local embedder artifact not found: {in_path}")
        with in_path.open("rb") as handle:
            self.vectorizer = pickle.load(handle)


class HostedGeminiEmbedder(EmbeddingProvider):
    """Hosted Gemini embedding API client via httpx REST calls."""

    provider_name = "hosted"

    def __init__(
        self,
        api_key: str,
        model_name: str = "gemini-embedding-001",
        timeout_seconds: int = 30,
        batch_size: int = 50,
    ) -> None:
        if not api_key.strip():
            raise EmbeddingError("GEMINI_API_KEY is required for hosted embeddings.")
        self.api_key = api_key
        self.model_name = model_name
        self.timeout_seconds = timeout_seconds
        self.batch_size = batch_size

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, 0), dtype=np.float32)

        model_id = self.model_name.removeprefix("models/")
        endpoint = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_id}:batchEmbedContents"
        )
        headers = {"x-goog-api-key": self.api_key, "Content-Type": "application/json"}
        vectors: list[list[float]] = []
        with httpx.Client(timeout=self.timeout_seconds) as client:
            for start in range(0, len(texts), self.batch_size):
                batch = texts[start : start + self.batch_size]
                payload = {
                    "requests": [
                        {
                            "model": f"models/{model_id}",
                            "content": {"parts": [{"text": text}]},
                        }
                        for text in batch
                    ]
                }
                resp = self._post_with_retry(client, endpoint, headers, payload)
                embeddings = resp.json().get("embeddings", [])
                if len(embeddings) != len(batch):
                    raise EmbeddingError("Hosted embedding response count mismatch.")
                for item in embeddings:
                    values = item.get("values")
                    if not values:
                        raise EmbeddingError("Hosted embedding response missing 'values'.")
                    vectors.append(values)

        arr = np.array(vectors, dtype=np.float32)
        return normalize(arr).astype(np.float32)

    def _post_with_retry(
        self,
        client: httpx.Client,
        endpoint: str,
        headers: dict[str, str],
        payload: dict[str, object],
    ) -> httpx.Response:
        """Send batch embedding request with RPM-aware backoff on 429/5xx."""
        retry_delays = (5.0, 15.0, 35.0, 65.0)
        last_status = 0
        for attempt in range(5):
            resp = client.post(endpoint, headers=headers, json=payload)
            last_status = resp.status_code
            if resp.status_code == 200:
                return resp
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < 4:
                time.sleep(retry_delays[attempt])
                continue
            raise EmbeddingError(f"Hosted embedding API error HTTP {resp.status_code}")
        raise EmbeddingError(f"Hosted embedding API error HTTP {last_status}")


def create_embedder(settings: Settings, override_provider: str | None = None) -> EmbeddingProvider:
    """Instantiate configured embedding provider ('hosted' or 'local')."""
    provider = (override_provider or settings.embedding_provider or "local").strip().lower()
    if provider == "hosted":
        model = settings.embedding_model.strip() or "gemini-embedding-001"
        return HostedGeminiEmbedder(
            api_key=settings.gemini_api_key,
            model_name=model,
            timeout_seconds=max(settings.llm_timeout_seconds, 30),
        )
    if provider == "local":
        model = settings.embedding_model.strip() or "char-wb-tfidf-3-5"
        if "embedding" in model:
            model = "char-wb-tfidf-3-5"
        return LocalTfidfEmbedder(model_name=model)
    raise EmbeddingError(f"Unsupported embedding provider: {provider!r}")
