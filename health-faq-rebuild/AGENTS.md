# CLAUDE.md: Rules for AI coding assistants

This file applies to Claude Code, Cursor, and any other AI assistant working in this repository. If you also use `.cursorrules` or `AGENTS.md`, keep them as copies of this file.

## 1. Read first
Before writing code, read the relevant documents in `docs/`:
- Scope and behaviour: `PRD.md`, `APP_FLOW.md`
- Architecture and stack: `TRD.md`
- Data shapes: `schema.md`, `openapi.yaml`
- Visual rules: `design.md`
- Current phase and exit criteria: `tracker.md`
If a request conflicts with these documents, stop and ask. Do not silently change the documents or the scope.

## 2. How to work
1. Work on one tracker phase at a time. Do not start a later phase early.
2. Make small, targeted edits to existing files. Do not rewrite whole files unless asked.
3. After each step, run the relevant tests and report the result as pass or fail with the command used.
4. Write or update tests in the same change as the code.
5. Keep code and examples minimal. No speculative features, no unused abstractions.
6. When something is ambiguous, ask one concise question rather than guessing.
7. Update `tracker.md` checkboxes when a task is truly finished.

## 3. Hard boundaries (ask before doing)
- Do not add, remove, or upgrade a dependency without asking. State the package, why it is needed, and the alternative.
- Do not change the database schema without a numbered migration and a `schema.md` update.
- Do not change API shapes without updating `openapi.yaml` and the contract tests.
- Do not change colors, fonts, or spacing outside `design.md` tokens.
- Do not touch `config/safety/*.yaml` or safety templates in `config/languages.yaml` except when asked; these are reviewed by native speakers.
- Never commit secrets, `.env`, the SQLite file, or generated embeddings.
- Never call a real LLM or embedding API from unit tests; use the mock provider and fixtures.

## 4. Safety rules (never relax)
1. Guardrail order is fixed: emergency, then dosage and diagnosis, then retrieval confidence. This runs before the cache.
2. Emergency and refusal responses are fixed templates. The LLM is never called on those paths.
3. Answers must come only from retrieved passages. If passages do not cover the question, say so.
4. Never log raw question text, IP addresses, or free-text feedback.
5. Never render model output as raw HTML. Use the safe markdown subset renderer.
6. Never hardcode model names; read them from settings.

## 5. Folder structure
```
backend/app/{api,core,safety,retrieval,generation,ingestion,speech,db}/
backend/tests/{unit,integration,contract}/
frontend/src/{components,hooks,lib,i18n,styles}/
config/  data/  docs/  scripts/
```
Put new code in the matching module from `TRD.md` section 3. Do not create new top-level folders without asking.

## 6. Naming and style

### Python
- Files and functions `snake_case`, classes `PascalCase`, constants `UPPER_SNAKE_CASE`.
- Type hints on all public functions. Pydantic models for all request and response bodies.
- Lint and format with ruff. Keep functions under about 40 lines.
- No bare `except`. Catch specific exceptions and log with the request id.
- Settings only through `core/settings.py`. No `os.environ` reads elsewhere.

### JavaScript and React
- Components `PascalCase.jsx`, hooks `useThing.js`, utilities `camelCase.js`.
- Function components and hooks only. Props destructured with defaults.
- Tailwind classes from tokens only. No inline hex colors.
- All user-visible text comes from `i18n` strings, never hardcoded in components.
- Every icon-only button has an `aria-label`.

### Git
- Branch per task: `feat/<short-name>`, `fix/<short-name>`.
- Commit messages: imperative, under 72 characters, reference the tracker phase.

## 7. Testing rules
- Unit tests for every module in `backend/tests/unit`.
- A safety test must exist for each new pattern or keyword, in the language it targets.
- Retrieval or generation changes must be followed by `scripts/run_eval.py` and the metrics compared to the previous run.
- Do not mark a task done while any test fails.

## 8. Documentation rules
- Plain style, no emojis, concise.
- Update the relevant document in the same change that alters behaviour.
- Record notable decisions in the `tracker.md` decisions log.

## 9. Things to avoid
- Copying v1 code without review; v1 is reference only.
- Adding features listed as out of scope in `PRD.md` section 6.
- Silent fallbacks that hide failures. Fallbacks must be labelled in the response (`generation_mode`) and in logs.
