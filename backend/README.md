# Multi-Cloud Decision Engine — FastAPI Backend

This folder is the Vercel Root Directory for the backend project (`multicloud-decision-engine-api`).

## Entrypoint & Runtime

- Vercel Python entrypoint: `api/index.py` (`from app.main import app`)
- FastAPI application factory: `app/main.py` (`create_app()`)
- Python version pinned in `.python-version`: `3.12`
- Runtime dependencies (`requirements.txt`): `fastapi`, `uvicorn[standard]`, `pydantic`, `pydantic-settings`, `sqlalchemy`, `pg8000`, `python-multipart`, `httpx`
- Development/security tooling (`requirements-dev.txt`): `pytest`, `pytest-cov`, `ruff`, `pip-audit`

## Authentication, Authorization & Rate Limiting

- Standard user accounts (`POST /v1/auth/register`, `POST /v1/auth/login`) hash passwords using **PBKDF2-HMAC-SHA256** (`600,000` iterations, 16-byte CSPRNG salt).
- Sessions issue CSPRNG opaque bearer tokens (`mcde_ses_*`) stored only as SHA-256 hashes in `auth_sessions` with finite expiration (`SESSION_TTL_HOURS`) and instant revocation via `POST /v1/auth/logout`.
- Interactive guests start isolated demo sessions via `POST /v1/auth/demo` (`is_demo=True`), scoping every `POST /v1/demo/load` workspace strictly to that visitor's `user_id`.
- Every project, finding, requirement profile, recommendation, graph, Blob upload, and Terraform artifact endpoint enforces bearer authentication and strict project ownership (`403 FORBIDDEN` even when IDs are known).
- Auth, demo creation, write, and upload routes enforce **database-backed shared rate limiting** (`rate_limit_counters`, `429 RATE_LIMIT_EXCEEDED` with `Retry-After`) so limits remain consistent across multiple Vercel serverless instances (falling back to in-process memory only when no DB is configured).
- Production region (`bom1` Mumbai) and test/dev exclusions are configured via `vercel.json` and `.vercelignore`.

## Database & Safe Additive Migrations

- **Local development:** Defaults to SQLite (`sqlite:///./data/demo.db`) when `DATABASE_URL` is omitted and `VERCEL` is unset.
- **Vercel / Production:** Refuses local SQLite fallback by default (`503 DATABASE_NOT_CONFIGURED`); requires an external PostgreSQL URL via `DATABASE_URL` (or Supabase integration variables). Uses `NullPool` and strips unsupported libpq query options (`sslmode`, `pgbouncer`, `supa`) while preserving TLS (`ssl_context`) for `pg8000`.
- **Schema initialization & migrations (`app/db/migrations.py`):** Runs `Base.metadata.create_all` plus idempotent `_apply_additive_migrations` (safe `ALTER TABLE users ADD COLUMN ...` for `password_hash`, `is_demo`, `is_active`, `updated_at`) without destructive resets, and periodically cleans expired sessions, pending Blob uploads, and stale demo records. Startup errors are sanitized via `sanitize_log_text` before logging. See `../docs/DATABASE_SCHEMA.sql` for PostgreSQL DDL reference.

## ZIP & Vercel Blob Upload Architecture

- `GET /v1/uploads/capabilities` reports exact server limits (`maxDirectZipMB=4.0` on Vercel serverless to reserve multipart/header headroom under Vercel's 4.5 MB cap; `50` MB locally).
- When `BLOB_READ_WRITE_TOKEN` is configured, files exceeding the direct serverless cap use a 3-step server-authorized flow (`POST /v1/projects/{id}/uploads/blob-init` -> `@vercel/blob/client` `blob-token` HMAC-SHA256 token exchange -> `POST /v1/projects/{id}/uploads/blob-ingest`).
- Backend verifies `blobUrl` strictly against `https://<storeId>.<BLOB_ACCESS_MODE>.blob.vercel-storage.com/<authorized_pathname>` (`follow_redirects=False`), validates ZIP traversal / ZIP bomb / encryption / symlinks, and executes `delete_blob_object` inside a `finally:` block.

## Local Run & Verification

### Linux / macOS
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

### Windows (PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8000
```

### Checks (Linux / macOS / Windows inside `.venv`)
```bash
ruff check .
python -m pytest -v --cov=app --cov-report=term-missing
pip-audit -r requirements.txt
```
