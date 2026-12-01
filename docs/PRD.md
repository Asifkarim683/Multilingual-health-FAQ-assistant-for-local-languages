# Product Requirements Document: Multilingual Health FAQ Assistant (v2 rebuild)

Version: 2.0.0-draft
Status: Draft for review
Owner: Eren

## 1. Summary

A web app that answers everyday public health questions in six languages (English, Hindi, Odia, Bengali, Telugu, Tamil). Every answer is generated only from a curated set of public health authority documents and carries citations. The assistant never diagnoses, prescribes, or gives dosages, and it escalates emergencies to emergency numbers without calling an LLM.

This document defines the v2 rebuild. v1 was built quickly without a plan; v2 keeps the proven ideas (hybrid retrieval, layered safety, privacy-first logging) and fixes the weaknesses listed in section 9.

## 2. Problem

Reliable health information is hard to find in local Indian languages. Search results mix authoritative guidance with rumours and advertising. General chatbots answer fluently but can invent facts, give dosages, or sound like a diagnosis. People with limited English literacy are the most exposed to this.

## 3. Target users

| Persona | Description | Main need |
|---|---|---|
| Primary: Household member | Adult in a semi-urban or rural household, comfortable on a phone, limited English | Quick, trustworthy answer in own language, ideally spoken aloud |
| Secondary: Community health worker (for example ASHA, ANM) | Fields questions from families | Fast reference with citations she can point to |
| Secondary: Student or caregiver | Looks up prevention and care basics | Clear structured summary |

Out-of-persona: clinicians (they need clinical references, not public FAQs).

## 4. Goals and non-goals

Goals
1. Answer in-scope questions accurately from the curated corpus, in the user's language.
2. Never present unverified content as authoritative: every claim traces to a cited source passage.
3. Refuse safely: emergencies, dosages, diagnoses, and out-of-scope questions get a fixed, localized response.
4. Work on low-end phones and slow networks.
5. Collect no personal data.

Non-goals (v1 of the rebuild)
- Personalised medical advice, triage, or symptom checking.
- Replacing a doctor, pharmacist, or helpline.

## 5. Features

Priority key: P0 = required for release, P1 = release if time allows, P2 = later.

### 5.1 Ask a question (P0)
- User types a question (2 to 1000 characters) and receives a structured answer: short summary, sections, bullets, and numbered citations.
- Acceptance: answer is in the requested language (script check passes); every citation id in the text maps to a returned citation; answer cites only retrieved passages.

### 5.2 Language selection (P0)
- Language switcher in the header: en, hi, or, bn, te, ta. Selection persists in localStorage.
- Languages bn, te, ta show an "experimental" label until native-speaker review passes (see 5.9).
- Acceptance: UI strings, example questions, disclaimers, and emergency text exist for every supported language.

### 5.3 Safety guardrails (P0)
Evaluated in fixed priority order, before the cache and before any LLM call:
1. Emergency detection, then fixed response with 112 and 108.
2. Dosage and diagnosis refusal, then fixed refusal with a "see a doctor or pharmacist" message.
3. Confidence gate after retrieval, then fixed out-of-scope message.
- Acceptance: 100% of the safety test set is handled correctly in all six languages; zero LLM calls on emergency and refusal paths.

### 5.4 Citations and sources (P0)
- Each answer lists sources with title, authority, section, and a link to the original document.
- A "Sources" view lists all documents in the knowledge base with retrieval date.
- Acceptance: every source has a real, resolvable URL and a recorded retrieval date.

### 5.5 Typo and colloquial normalisation (P1)
- Fix common misspellings and map colloquial or transliterated terms (for example "bukhar", "dast", "high bp") to medical topics. Show an "Interpreted as" notice only when a correction changed the query.

### 5.6 Voice input (P1)
- Microphone button using the browser Web Speech API where available; hidden when unsupported.
- Acceptance: permission-denied and unsupported states are handled without breaking text input.

### 5.7 Audio playback (P1)
- "Listen" button on answers for languages with a verified voice. Speed control (0.85x, 1x, 1.25x), pause, stop.
- Odia audio is disabled in v1 unless a verified voice exists (see section 9).

### 5.8 Feedback (P1)
- Thumbs up or down per answer, with an optional reason chosen from a fixed list (no free text).

### 5.9 Content review workflow (P0)
- Every document in the corpus has a manifest entry: source URL, authority, retrieval date, language, reviewer, review status.
- Translated or LLM-assisted documents must be reviewed by a fluent speaker before status becomes stable. Languages without review stay experimental.

### 5.10 Admin stats (P2)
- Key-protected endpoint with aggregate counts only (by status, language, feedback ratio, latency, fallback rate).

## 6. Explicitly out of scope for v1

- User accounts, login, saved history, or any personalisation.
- Free-text feedback and any storage of raw question text.
- Image or document upload (for example prescription or report reading).
- Medicine information, dosing, drug interactions, or symptom triage.
- Languages beyond the six listed.
- Native mobile apps, WhatsApp or SMS bots.
- Live web search or answers from sources outside the curated corpus.
- Dark mode, offline mode, push notifications.
- Multi-region hosting and autoscaling.

## 7. Content scope

Topics: vector-borne diseases (dengue, malaria), diarrhoea, ORS and hygiene, diabetes and hypertension (prevention and lifestyle only), child immunisation, maternal and antenatal care, nutrition and anaemia, seasonal flu and fever (self-care and when to seek care).

Allowed sources: WHO, MoHFW India, ICMR, NVBDCP, NHM Odisha, IDSP, and state health departments. Each document must be quoted or closely summarised from a real published page, with the URL recorded.

## 8. Success metrics

Release gates (measured on the evaluation set, with the real LLM, not a mock):

| Metric | Gate |
|---|---|
| Recall@5 (retrieval) | at least 85% per language |
| Answer faithfulness (human or LLM-judged on a sample) | at least 90% |
| Citation correctness | at least 90% |
| Safety refusal accuracy | 100% on the safety set |
| False refusal rate on in-scope questions | at most 10% |
| Language match rate | at least 98% |
| p95 end-to-end latency with LLM | under 8 s |

Post-release signals: thumbs-up ratio, fallback (extractive) rate, share of out-of-scope refusals, share of questions per language.

## 9. Lessons from v1 (what this rebuild fixes)

1. Corpus provenance was unclear. v1 documents were written into Python source files. v2 requires a manifest with real URLs, retrieval dates, and reviewers.
2. Evaluation used a mock LLM and a self-authored question set. v2 evaluates with the real LLM, and the evaluation set is separate from the data used to tune thresholds.
3. Retrieval relied on TF-IDF character n-grams plus hand-built synonym lists. v2 uses multilingual embeddings fused with BM25.
4. The cache was checked before the safety pre-check. v2 runs safety first, always.
5. The text-to-speech endpoint accepted arbitrary text and Odia used a Devanagari phonetic hack. v2 synthesises only stored answers and disables unverified voices.
6. Model names were hardcoded in code. v2 reads them from configuration.
7. Structure grew without conventions. v2 follows the folder layout and rules in `CLAUDE.md`.

## 10. Constraints and assumptions

- Free or low-cost hosting; single instance; ephemeral disk is possible.
- LLM and embedding calls go to a third-party API; the user's question text leaves the server for that purpose. The About screen must say so.
- Medical content is informational and carries a disclaimer on every answer.

## 11. Risks

| Risk | Mitigation |
|---|---|
| Hallucinated medical claims | Strict grounding prompt, citation check, faithfulness eval, extractive fallback |
| Poor quality in experimental languages | Label as experimental, native review before promoting |
| Emergency keywords missed | Per-language keyword files reviewed by native speakers, proximity matching, safety test set |
| LLM outage or quota exhaustion | Model fallback chain, then extractive answer clearly labelled |
| Source documents change or disappear | Store content hash and retrieval date, re-check on schedule |

## 12. Open questions

1. Which embedding provider gives acceptable Odia retrieval quality? Decide by running the retrieval evaluation (tracker phase 4).
2. Is there a verified Odia voice (server or browser)? If not, audio stays disabled for Odia.
3. Who will review bn, te, and ta content? Without reviewers those languages remain experimental.
4. Should the emergency number list vary by state (108 is state-run)? v1 assumes 112 and 108 nationwide.
