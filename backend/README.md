# Multi-Cloud Decision Engine — FastAPI Backend

This folder is the Vercel Root Directory for the backend project (`multicloud-decision-engine-api`).

## Entrypoint & Runtime

- Entrypoint for Vercel Python runtime: `api/index.py` (`from app.main import app`)
- FastAPI application instance: `app/main.py` (`app = create_app()`)
- Python version pinned in `.python-version`: `3.12`
- Production dependencies: `requirements.txt` (`fastapi`, `pydantic`, `pydantic-settings`, `sqlalchemy`, `pg8000`, `python-multipart`, `httpx`, `uvicorn[standard]`)

## Database Notes

- **Local development:** Defaults to SQLite (`sqlite:///./data/demo.db`) when `DATABASE_URL` is omitted and `VERCEL` is unset.
- **Deployed / Vercel:** Refuses local SQLite / `/tmp` fallback by default; requires an external PostgreSQL `DATABASE_URL` (e.g., Neon or Supabase). Uses `NullPool` and automatic `sslmode` normalization for `pg8000`.
- Tables and curated reference catalogue (`providers`, `regions`, `services`, `capabilities`, `price_records`) initialize idempotently on startup/first request. See `../docs/DATABASE_SCHEMA.sql` for the PostgreSQL DDL reference.

## Local Run & Tests

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Run tests:
```bash
.venv/bin/pytest -v
```
