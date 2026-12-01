"""Okapi BM25 sparse keyword index with Unicode-aware Indic script tokenization."""

from __future__ import annotations

import math
import unicodedata
from collections import Counter, defaultdict

import numpy as np

STOPWORDS: frozenset[str] = frozenset(
    {
        # English
        "a", "an", "the", "and", "or", "but", "if", "because", "as", "what", "which",
        "who", "whom", "whose", "with", "at", "by", "from", "into", "up", "down",
        "this", "that", "these", "those", "then", "just", "so", "than", "such", "both",
        "through", "about", "for", "is", "of", "while", "during", "to", "in",
        "out", "on", "off", "over", "under", "again", "further", "once", "here", "there",
        "when", "where", "why", "how", "all", "any", "each", "few", "more",
        "most", "other", "some", "no", "nor", "not", "only", "own", "same", "too",
        "very", "can", "will", "should", "now", "are", "was", "were", "be",
        "been", "being", "have", "has", "had", "do", "does", "did", "doing",
        # Hindi
        "है", "हैं", "के", "की", "का", "को", "में", "से", "पर", "और", "या", "तो",
        "भी", "यह", "वह", "क्या", "हुआ", "हुए", "हुई", "द्वारा", "था", "थे", "थी",
        "कौन", "किस", "कैसे", "कहाँ", "कब",
        # Odia
        "ହେଉଛି", "ଏବଂ", "ଓ", "ବା", "ର", "କୁ", "ରେ", "କଣ", "କିପରି", "ଏହି", "ସେହି",
        "ଦ୍ୱାରା", "ପାଇଁ", "ଥିଲା", "ଅଟେ", "କିଏ",
        # Bengali
        "হয়", "এবং", "ও", "বা", "এর", "কে", "তে", "কি", "কিভাবে", "এই", "সেই",
        "দ্বারা", "জন্য", "ছিল", "কার", "কোথায়", "কখন",
        # Telugu
        "మరియు", "లేదా", "యొక్క", "లో", "కి", "కు", "ఏమిటి", "ఎలా", "ఈ", "ఆ",
        "ద్వారా", "కోసం", "ఎవరు", "ఎక్కడ", "ఎప్పుడు",
        # Tamil
        "மற்றும்", "அல்லது", "இன்", "இல்", "க்கு", "என்ன", "எப்படி", "இந்த", "அந்த",
        "மூலம்", "ஆகும்", "யார்", "எங்கு", "எப்போது",
    }
)


def tokenize_multilingual(text: str, filter_stopwords: bool = True) -> list[str]:
    """Tokenize text keeping Unicode Letters (L), Combining Marks (M), and Numbers (N)."""
    if not text:
        return []

    normalized = unicodedata.normalize("NFC", text).lower()
    tokens: list[str] = []
    current: list[str] = []

    for char in normalized:
        if unicodedata.category(char).startswith(("L", "M", "N")):
            current.append(char)
        elif current:
            token = "".join(current)
            if (not filter_stopwords or token not in STOPWORDS) and len(token) > 1:
                tokens.append(token)
            current = []

    if current:
        token = "".join(current)
        if (not filter_stopwords or token not in STOPWORDS) and len(token) > 1:
            tokens.append(token)

    return tokens


class BM25Index:
    """In-memory Okapi BM25 index."""

    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.corpus_size = 0
        self.avg_doc_len = 0.0
        self.doc_lens: list[int] = []
        self.doc_term_freqs: list[Counter[str]] = []
        self.doc_freqs: dict[str, int] = defaultdict(int)
        self.idf: dict[str, float] = {}

    def fit(self, corpus: list[str]) -> None:
        """Build term frequencies and IDF table for corpus."""
        self.corpus_size = len(corpus)
        self.doc_lens = []
        self.doc_term_freqs = []
        self.doc_freqs = defaultdict(int)
        self.idf = {}
        if self.corpus_size == 0:
            self.avg_doc_len = 0.0
            return

        total_len = 0
        for doc in corpus:
            tokens = tokenize_multilingual(doc)
            self.doc_lens.append(len(tokens))
            total_len += len(tokens)
            tf = Counter(tokens)
            self.doc_term_freqs.append(tf)
            for term in tf:
                self.doc_freqs[term] += 1

        self.avg_doc_len = total_len / self.corpus_size
        for term, df in self.doc_freqs.items():
            self.idf[term] = math.log(1.0 + (self.corpus_size - df + 0.5) / (df + 0.5))

    def get_scores(self, query: str) -> np.ndarray:
        """Compute BM25 score per document for the query."""
        scores = np.zeros(self.corpus_size, dtype=np.float32)
        if self.corpus_size == 0:
            return scores

        query_tokens = tokenize_multilingual(query)
        avg_len = self.avg_doc_len if self.avg_doc_len > 0 else 1.0

        for token in query_tokens:
            idf = self.idf.get(token)
            if idf is None:
                continue
            for idx, tf_map in enumerate(self.doc_term_freqs):
                tf = tf_map.get(token, 0)
                if tf == 0:
                    continue
                denom = tf + self.k1 * (1.0 - self.b + self.b * (self.doc_lens[idx] / avg_len))
                scores[idx] += idf * (tf * (self.k1 + 1.0)) / denom

        return scores
