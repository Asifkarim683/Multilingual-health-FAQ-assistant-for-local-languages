"""Phase 1 source collector: fetches verified WHO/NHM English pages and writes manifest.yaml."""

from __future__ import annotations

import html
import re
import sys
import unicodedata
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

import yaml

ROOT_DIR = Path(__file__).resolve().parent.parent
V1_INGESTION_DIR = ROOT_DIR.parent / "src" / "ingestion"
BACKEND_DIR = ROOT_DIR / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.ingestion.manifest import compute_file_sha256  # noqa: E402

RETRIEVAL_DATE = date(2026, 12, 1)

ENGLISH_SOURCES: list[dict[str, str]] = [
    {
        "source_id": "who-dengue-en-001",
        "title": "Dengue and severe dengue",
        "authority": "WHO",
        "url": "https://www.who.int/news-room/fact-sheets/detail/dengue-and-severe-dengue",
        "topic": "vector_borne",
        "license_note": "WHO fact sheet, educational public health guidance with attribution",
        "extractor": "who_article",
    },
    {
        "source_id": "who-malaria-en-001",
        "title": "Malaria",
        "authority": "WHO",
        "url": "https://www.who.int/news-room/fact-sheets/detail/malaria",
        "topic": "vector_borne",
        "license_note": "WHO fact sheet, educational public health guidance with attribution",
        "extractor": "who_article",
    },
    {
        "source_id": "who-india-dengue-en-001",
        "title": "Dengue in the South-East Asia Region",
        "authority": "WHO",
        "url": "https://www.who.int/india/health-topics/dengue",
        "topic": "vector_borne",
        "license_note": "WHO India / SEARO health topic guidance with attribution",
        "extractor": "who_article",
    },
    {
        "source_id": "who-diarrhoea-en-001",
        "title": "Diarrhoeal disease",
        "authority": "WHO",
        "url": "https://www.who.int/news-room/fact-sheets/detail/diarrhoeal-disease",
        "topic": "diarrhoea_ors",
        "license_note": "WHO fact sheet, educational public health guidance with attribution",
        "extractor": "who_article",
    },
    {
        "source_id": "who-drinking-water-en-001",
        "title": "Drinking-water",
        "authority": "WHO",
        "url": "https://www.who.int/news-room/fact-sheets/detail/drinking-water",
        "topic": "diarrhoea_ors",
        "license_note": "WHO fact sheet, educational public health guidance with attribution",
        "extractor": "who_article",
    },
    {
        "source_id": "who-diabetes-en-001",
        "title": "Diabetes",
        "authority": "WHO",
        "url": "https://www.who.int/news-room/fact-sheets/detail/diabetes",
        "topic": "diabetes",
        "license_note": "WHO fact sheet, educational public health guidance with attribution",
        "extractor": "who_article",
    },
    {
        "source_id": "who-india-diabetes-en-001",
        "title": "Diabetes in India",
        "authority": "WHO",
        "url": "https://www.who.int/india/health-topics/diabetes",
        "topic": "diabetes",
        "license_note": "WHO India health topic guidance with attribution",
        "extractor": "who_article",
    },
    {
        "source_id": "who-hypertension-en-001",
        "title": "Hypertension",
        "authority": "WHO",
        "url": "https://www.who.int/news-room/fact-sheets/detail/hypertension",
        "topic": "hypertension",
        "license_note": "WHO fact sheet, educational public health guidance with attribution",
        "extractor": "who_article",
    },
    {
        "source_id": "who-immunisation-en-001",
        "title": "Immunization coverage",
        "authority": "WHO",
        "url": "https://www.who.int/news-room/fact-sheets/detail/immunization-coverage",
        "topic": "immunisation",
        "license_note": "WHO fact sheet, educational public health guidance with attribution",
        "extractor": "who_article",
    },
    {
        "source_id": "nhm-immunisation-en-001",
        "title": "Universal Immunization Programme (UIP)",
        "authority": "MoHFW",
        "url": "https://nhm.gov.in/index1.php?lang=1&level=2&sublinkid=824&lid=220",
        "topic": "immunisation",
        "license_note": "Government of India NHM public health guidance with attribution",
        "extractor": "nhm_cms",
    },
    {
        "source_id": "who-maternal-en-001",
        "title": "Maternal mortality and antenatal care",
        "authority": "WHO",
        "url": "https://www.who.int/news-room/fact-sheets/detail/maternal-mortality",
        "topic": "maternal_care",
        "license_note": "WHO fact sheet, educational public health guidance with attribution",
        "extractor": "who_article",
    },
    {
        "source_id": "nhm-maternal-en-001",
        "title": "Maternal Health (RMNCH+A and SUMAN)",
        "authority": "MoHFW",
        "url": "https://nhm.gov.in/index1.php?lang=1&level=2&sublinkid=822&lid=218",
        "topic": "maternal_care",
        "license_note": "Government of India NHM public health guidance with attribution",
        "extractor": "nhm_cms",
    },
    {
        "source_id": "who-anaemia-en-001",
        "title": "Anaemia",
        "authority": "WHO",
        "url": "https://www.who.int/news-room/fact-sheets/detail/anaemia",
        "topic": "nutrition_anaemia",
        "license_note": "WHO fact sheet, educational public health guidance with attribution",
        "extractor": "who_article",
    },
    {
        "source_id": "who-healthy-diet-en-001",
        "title": "Healthy diet",
        "authority": "WHO",
        "url": "https://www.who.int/news-room/fact-sheets/detail/healthy-diet",
        "topic": "nutrition_anaemia",
        "license_note": "WHO fact sheet, educational public health guidance with attribution",
        "extractor": "who_article",
    },
    {
        "source_id": "who-influenza-en-001",
        "title": "Influenza (seasonal)",
        "authority": "WHO",
        "url": "https://www.who.int/news-room/fact-sheets/detail/influenza-(seasonal)",
        "topic": "fever_flu",
        "license_note": "WHO fact sheet, educational public health guidance with attribution",
        "extractor": "who_article",
    },
]

# Maps v1 topic labels to schema.md topic slugs and verified real source URLs
INDIC_TOPIC_MAP: dict[str, dict[str, str]] = {
    "Vector-borne diseases": {
        "topic": "vector_borne",
        "slug": "dengue",
        "authority": "WHO",
        "url": "https://www.who.int/news-room/fact-sheets/detail/dengue-and-severe-dengue",
        "license_note": "Translated from WHO and NVBDCP public health guidance with attribution",
    },
    "Hygiene, water safety, diarrhea and ORS": {
        "topic": "diarrhoea_ors",
        "slug": "diarrhoea",
        "authority": "WHO",
        "url": "https://www.who.int/news-room/fact-sheets/detail/diarrhoeal-disease",
        "license_note": "Translated from WHO diarrhoeal disease guidance with attribution",
    },
    "Hygiene and ORS": {
        "topic": "diarrhoea_ors",
        "slug": "diarrhoea",
        "authority": "WHO",
        "url": "https://www.who.int/news-room/fact-sheets/detail/diarrhoeal-disease",
        "license_note": "Translated from WHO diarrhoeal disease guidance with attribution",
    },
    "Diabetes basics and lifestyle": {
        "topic": "diabetes",
        "slug": "diabetes",
        "authority": "WHO",
        "url": "https://www.who.int/news-room/fact-sheets/detail/diabetes",
        "license_note": "Translated from WHO diabetes guidance with attribution",
    },
    "Hypertension basics and lifestyle": {
        "topic": "hypertension",
        "slug": "hypertension",
        "authority": "WHO",
        "url": "https://www.who.int/news-room/fact-sheets/detail/hypertension",
        "license_note": "Translated from WHO hypertension guidance with attribution",
    },
    "Hypertension basics and management": {
        "topic": "hypertension",
        "slug": "hypertension",
        "authority": "WHO",
        "url": "https://www.who.int/news-room/fact-sheets/detail/hypertension",
        "license_note": "Translated from WHO hypertension guidance with attribution",
    },
    "Child immunization schedule": {
        "topic": "immunisation",
        "slug": "immunisation",
        "authority": "MoHFW",
        "url": "https://nhm.gov.in/index1.php?lang=1&level=2&sublinkid=824&lid=220",
        "license_note": "Translated from MoHFW NHM immunization guidance with attribution",
    },
    "Immunization schedule basics": {
        "topic": "immunisation",
        "slug": "immunisation",
        "authority": "MoHFW",
        "url": "https://nhm.gov.in/index1.php?lang=1&level=2&sublinkid=824&lid=220",
        "license_note": "Translated from MoHFW NHM immunization guidance with attribution",
    },
    "Maternal health and pregnancy care basics": {
        "topic": "maternal_care",
        "slug": "maternal",
        "authority": "MoHFW",
        "url": "https://nhm.gov.in/index1.php?lang=1&level=2&sublinkid=822&lid=218",
        "license_note": "Translated from MoHFW NHM maternal health guidance with attribution",
    },
    "Maternal care basics (ANC, nutrition, danger signs)": {
        "topic": "maternal_care",
        "slug": "maternal",
        "authority": "MoHFW",
        "url": "https://nhm.gov.in/index1.php?lang=1&level=2&sublinkid=822&lid=218",
        "license_note": "Translated from MoHFW NHM maternal health guidance with attribution",
    },
    "Nutrition and anemia": {
        "topic": "nutrition_anaemia",
        "slug": "anaemia",
        "authority": "WHO",
        "url": "https://www.who.int/news-room/fact-sheets/detail/anaemia",
        "license_note": "Translated from WHO anaemia and nutrition guidance with attribution",
    },
    "Seasonal illnesses (flu, fever when to seek care)": {
        "topic": "fever_flu",
        "slug": "influenza",
        "authority": "WHO",
        "url": "https://www.who.int/news-room/fact-sheets/detail/influenza-(seasonal)",
        "license_note": "Translated from WHO seasonal influenza guidance with attribution",
    },
}


def clean_text_nfc(text: str) -> str:
    """Normalize to Unicode NFC and remove control characters/excess whitespace."""
    normalized = unicodedata.normalize("NFC", text)
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", " ", normalized)
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in cleaned.splitlines()]
    non_empty = [line for line in lines if line]
    return "\n".join(non_empty) + "\n"


def extract_who_article(raw_html: str) -> str:
    """Extract clean article body from WHO fact sheet or topic HTML."""
    match = re.search(r"<article[^>]*>(.*?)</article>", raw_html, re.S)
    body = match.group(1) if match else raw_html
    body = re.sub(r"<(script|style|nav|header|footer)[^>]*>.*?</\1>", " ", body, flags=re.S | re.I)
    body = re.sub(r"</(p|h1|h2|h3|h4|li|tr|div)>", "\n", body, flags=re.I)
    body = re.sub(r"<[^>]+>", " ", body)
    text = html.unescape(body)
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines() if line.strip()]

    filtered: list[str] = []
    for line in lines:
        if line in ("© WHO India", "©", "Credits", "Technical links", "-"):
            continue
        if line in ("References", "Related", "News", "More"):
            break
        filtered.append(line)
    return clean_text_nfc("\n".join(filtered))


def extract_nhm_cms(raw_html: str) -> str:
    """Extract clean guidance text from MoHFW NHM cmscontent HTML container."""
    idx = raw_html.find('id="cmscontent"')
    if idx == -1:
        idx = raw_html.find("id='cmscontent'")
    snippet = raw_html[idx:] if idx != -1 else raw_html
    end_idx = snippet.find("<!--right_inner_box-->")
    if end_idx != -1:
        snippet = snippet[:end_idx]

    snippet = re.sub(r"<(script|style|nav)[^>]*>.*?</\1>", " ", snippet, flags=re.S | re.I)
    snippet = re.sub(r"</(p|h1|h2|h3|h4|li|tr|div)>", "\n", snippet, flags=re.I)
    snippet = re.sub(r"<[^>]+>", " ", snippet)
    text = html.unescape(snippet)
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines() if line.strip()]

    filtered: list[str] = []
    for line in lines:
        if line.startswith('id="cmscontent">') or line.startswith("id='cmscontent'>"):
            line = re.sub(r"^id=['\"]cmscontent['\"]>", "", line).strip()
        if not line or line.startswith("Your browser does not support"):
            continue
        if line.startswith("IEC Materials") or line.startswith("Guidelines-"):
            break
        filtered.append(line)
    return clean_text_nfc("\n".join(filtered))


def fetch_url_text(url: str, extractor: str) -> str:
    """Download HTML page and run the matching clean text extractor."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw_html = resp.read().decode("utf-8", "ignore")
    if extractor == "nhm_cms":
        return extract_nhm_cms(raw_html)
    return extract_who_article(raw_html)


def write_source_and_entry(
    sources_dir: Path,
    source_id: str,
    title: str,
    authority: str,
    url: str,
    language: str,
    topic: str,
    license_note: str,
    origin: str,
    text: str,
) -> dict[str, Any]:
    """Save text file and return manifest dictionary entry with computed SHA-256."""
    out_path = sources_dir / language / f"{source_id}.txt"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text, encoding="utf-8")
    return {
        "source_id": source_id,
        "title": title,
        "authority": authority,
        "url": url,
        "language": language,
        "topic": topic,
        "retrieved_at": RETRIEVAL_DATE.isoformat(),
        "content_hash": compute_file_sha256(out_path),
        "license_note": license_note,
        "origin": origin,
        "review_status": "pending",
        "reviewed_by": None,
        "reviewed_at": None,
    }


def main() -> int:
    sources_dir = ROOT_DIR / "data" / "sources"
    manifest_entries: list[dict[str, Any]] = []

    print("Fetching verified English WHO / MoHFW pages...")
    for src in ENGLISH_SOURCES:
        text = fetch_url_text(src["url"], src["extractor"])
        entry = write_source_and_entry(
            sources_dir=sources_dir,
            source_id=src["source_id"],
            title=src["title"],
            authority=src["authority"],
            url=src["url"],
            language="en",
            topic=src["topic"],
            license_note=src["license_note"],
            origin="original",
            text=text,
        )
        manifest_entries.append(entry)
        print(f"  [en] {src['source_id']}: {len(text)} chars")

    if V1_INGESTION_DIR.exists():
        import importlib.util

        def _load_py_list(file_path: Path, attr: str) -> list[dict[str, Any]]:
            spec = importlib.util.spec_from_file_location(file_path.stem, file_path)
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return list(getattr(mod, attr, []))
            return []

        v1_docs = _load_py_list(
            V1_INGESTION_DIR / "curated_sources.py", "OFFICIAL_HEALTH_DOCUMENTS"
        )
        v1_docs.extend(
            _load_py_list(V1_INGESTION_DIR / "sources_expansion.py", "EXPANDED_HEALTH_DOCUMENTS")
        )

        print("Importing localized Indic draft texts mapped to verified URLs...")
        for doc in v1_docs:
            lang = doc["language"]
            if lang == "en":
                continue
            mapping = INDIC_TOPIC_MAP[doc["topic"]]
            auth_slug = mapping["authority"].lower()
            source_id = f"{auth_slug}-{mapping['slug']}-{lang}-001"
            clean_txt = clean_text_nfc(doc["text"])
            entry = write_source_and_entry(
                sources_dir=sources_dir,
                source_id=source_id,
                title=doc["title"],
                authority=mapping["authority"],
                url=mapping["url"],
                language=lang,
                topic=mapping["topic"],
                license_note=mapping["license_note"],
                origin="translated",
                text=clean_txt,
            )
            manifest_entries.append(entry)
            print(f"  [{lang}] {source_id}: {len(clean_txt)} chars")

    manifest_path = sources_dir / "manifest.yaml"
    manifest_path.write_text(
        yaml.safe_dump(manifest_entries, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    print(f"Wrote {len(manifest_entries)} entries to {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
