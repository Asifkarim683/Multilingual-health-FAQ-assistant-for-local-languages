"""Unit tests for Unicode NFC cleaner and multi-script sentence chunker."""

from __future__ import annotations

import unicodedata

from app.ingestion.chunker import (
    approximate_token_count,
    chunk_document,
    split_into_sentences,
)
from app.ingestion.cleaner import clean_health_text


def test_cleaner_normalizes_nfc_strips_controls_and_preserves_danda() -> None:
    decomposed = unicodedata.normalize("NFD", "डेंगू बुखार के लक्षण।\x00\u200b\n\n\n---   \n")
    cleaned = clean_health_text(decomposed)
    assert unicodedata.is_normalized("NFC", cleaned)
    assert "।" in cleaned
    assert "\x00" not in cleaned
    assert "\u200b" not in cleaned
    assert "---" not in cleaned


def test_sentence_splitter_handles_indic_and_latin_scripts() -> None:
    samples = {
        "en": "First sentence. Second sentence! Third sentence?",
        "hi": "पहला वाक्य। दूसरा वाक्य॥ तीसरा वाक्य।",
        "or": "ପ୍ରଥମ ବାକ୍ୟ। ଦ୍ୱିତୀୟ ବାକ୍ୟ।",
        "bn": "প্রথম বাক্য। দ্বিতীয় বাক্য।",
        "te": "మొదటి వాక్యం. రెండవ వాక్యం.",
        "ta": "முதல் வாக்கியம். இரண்டாவது வாக்கியம்.",
    }
    for lang, text in samples.items():
        parts = split_into_sentences(text)
        assert len(parts) >= 2, f"Expected multiple sentences for {lang}"


def test_chunk_document_respects_size_overlap_and_row_indices() -> None:
    sentences = [f"Sentence number {i} discusses dengue prevention steps." for i in range(1, 35)]
    text = " ".join(sentences)
    chunks = chunk_document(
        source_id="who-dengue-en-001",
        text=text,
        language="en",
        topic="vector_borne",
        section="Prevention",
        target_chunk_size=60,
        chunk_overlap=15,
        start_row=5,
    )
    assert len(chunks) >= 3
    assert chunks[0].chunk_id == "who-dengue-en-001#001"
    assert chunks[0].row == 5
    assert chunks[1].row == 6
    assert chunks[0].content_hash.startswith("sha256:")
    assert approximate_token_count(chunks[0].text) <= 65
