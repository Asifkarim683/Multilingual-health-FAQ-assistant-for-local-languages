# Multilingual Health FAQ Assistant

A retrieval-augmented web app that answers everyday public health questions in English, Hindi, Odia, Bengali, Telugu, and Tamil, using only curated public health documents. It does not diagnose, prescribe, or give dosages, and it escalates emergencies to 112 and 108.

This README is also the operations runbook. For design and scope see `docs/`.

## Documents

| File | Purpose |
|---|---|
| `docs/PRD.md` | Problem, users, features, out of scope |
| `docs/TRD.md` | Architecture and stack |
| `docs/APP_FLOW.md` | Screens, flows, edge states |
| `docs/design.md` | Colors, type, spacing, components |
| `docs/schema.md` | Database and file schemas |
| `docs/tracker.md` | Build phases and progress |
| `docs/testing.md` | Test cases and release gate |
| `docs/openapi.yaml` | API contract |
| `CLAUDE.md` | Rules for AI assistants |

## 1. Prerequisites
- Python 3.13
- Node.js 20 or newer
- Git
- Docker (optional, for container runs)
- A Gemini API key (or set `LLM_PROVIDER=mock` for offline work)

## 2. Install

PowerShell (Windows):
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e "backend[dev]"
cd frontend; npm ci; cd ..
Copy-Item .env.example .env
```

Bash (macOS, Linux):
```bash
python -m venv .venv && source .venv/bin/activate
pip install -e "backend[dev]"
(cd frontend && npm ci)
cp .env.example .env
```

Edit `.env` and fill in the values. See the comments in `.env.example`.

## 3. Build the knowledge base index
Run whenever documents in `data/sources` change.
```bash
python scripts/build_index.py
```
This validates `data/sources/manifest.yaml`, chunks documents, computes embeddings, and writes `data/processed/`. Check the printed counts per language.

## 4. Run locally
```bash
# Terminal 1: API on port 8000
uvicorn backend.app.main:app --reload --port 8000

# Terminal 2: frontend on port 5173 (proxies /api to 8000)
cd frontend && npm run dev
```
Open http://localhost:5173. API docs are at http://localhost:8000/docs.

## 5. Test
```bash
pytest backend/tests                       # unit, integration, contract
cd frontend && npm test && cd ..           # frontend tests
python scripts/run_eval.py                 # evaluation (uses real providers)
```
Before a release, complete the checklist in `docs/testing.md`.

## 6. Production build
```bash
cd frontend && npm run build && cd ..      # outputs frontend/dist
docker build -t health-faq .
docker run --rm -p 8000:8000 --env-file .env health-faq
```
The API serves the built frontend, so the whole app is available at http://localhost:8000.

## 7. Deploy (Render)
1. Push the repository to GitHub.
2. In Render, create a Web Service from the repository using the Dockerfile (see `render.yaml`).
3. Set environment variables from `.env.example` in the Render dashboard. Set `APP_ENV=production` and `TRUST_PROXY=true`. Never commit secrets.
4. Set the health check path to `/api/health`.
5. After deploy, run the smoke test:
```bash
python scripts/smoke_test.py https://<your-service>.onrender.com
```
The smoke test checks health, languages, one in-scope question, one emergency question, and one refusal.

Notes: on free tiers the service can sleep when idle and the disk can be ephemeral, so SQLite logs may reset on redeploy.

## 8. Roll back a failed deployment
1. Check the failure in the Render deploy logs and `/api/health`.
2. In Render, open the service, go to Deploys, choose the last healthy deploy, and select Rollback.
3. Re-run the smoke test against the rolled-back service.
4. If the failure was caused by an index or config change, fix it on a branch, rebuild the index locally, run tests and evaluation, and redeploy.
5. For a bad knowledge base update specifically: revert the commit that changed `data/sources` or `data/processed` and redeploy.

Record the incident in the decisions log of `docs/tracker.md`.

## 9. Database backup and restore
The database holds only anonymous logs and feedback, but back it up if you rely on those statistics.

Backup:
```bash
python scripts/backup_db.py            # writes backups/health_assistant-YYYYMMDD-HHMM.db
```
The script uses SQLite's online backup, so it is safe while the API runs.

Restore:
1. Stop the API.
2. Copy the chosen backup over `data/health_assistant.db` (delete any `-wal` and `-shm` files next to it).
3. Start the API and check `/api/health`.
4. Run `python scripts/smoke_test.py http://localhost:8000`.

Cleanup of old logs (retention 90 days) runs with:
```bash
python scripts/cleanup_logs.py
```
Schedule it daily with Render cron or an equivalent.

## 10. Updating knowledge base content
1. Add or edit text files under `data/sources/<language>/`.
2. Update `data/sources/manifest.yaml` with URL, retrieval date, origin, and review status.
3. Run `python scripts/build_index.py`, then `python scripts/run_eval.py`.
4. Open a pull request. Content in a new language stays `experimental` until a fluent reviewer signs off.

## 11. Troubleshooting
| Symptom | Likely cause and fix |
|---|---|
| App will not start, mentions index | Run `python scripts/build_index.py`; check chunk and embedding counts match |
| Answers always say out of scope | `CONFIDENCE_THRESHOLD` too high or index missing; recalibrate |
| Every answer is labelled simplified | LLM key missing, model name invalid, or quota exhausted; check `/api/health` and model names in `.env` |
| Mic button missing | Browser does not support speech recognition; use Chrome or Edge |
| 429 errors in testing | Rate limit; raise `ASK_RATE_LIMIT_PER_MIN` locally |
| Garbled Indic text | Font failed to load; check network and `html[lang]` attribute |

## 12. Safety notice
This app provides general public health information only. It is not medical advice. In an emergency call 112 or 108.

## 13. License and attribution
Add the project license here. Every source document is attributed to its publisher in the Sources view.
