# Deployment Guide (Zero-Budget Free Tier, India / Mumbai `bom1`)

This guide provides step-by-step instructions to deploy **Multi-Cloud Decision Engine** on **₹0 free-tier infrastructure** prioritizing Indian regions (`bom1` / `ap-south-1`).

---

## 1. Architecture & Zero-Budget Platform Stack

| Component | Service & Free Plan | Region Strategy | Key Free-Tier Quotas |
|---|---|---|---|
| **Backend API (`backend/`)** | Vercel Hobby (`multicloud-decision-engine-api`) | `bom1` (Mumbai, configured via `backend/vercel.json`) | 100 GB Fast Data Transfer, single region (`bom1`) on Hobby, 4.5 MB request/response payload limit, 300s default Fluid Compute / 60s maxDuration override |
| **Frontend Web (`frontend/`)** | Vercel Hobby (`multicloud-decision-engine-web`) | Global Edge CDN | Unlimited static sites on Hobby, Vite SPA routing & security headers in `frontend/vercel.json` |
| **PostgreSQL Database** | **Supabase Free Plan** (currently linked via Vercel Marketplace) or **Neon Free Tier** | `ap-south-1` (Mumbai, AWS India) | Supabase: `500 MB` DB, `5 GB` transfer, pauses after `7` days of zero activity (manual wake); Neon: `1 GB` DB, `100 CU-hrs/mo`, scales to zero after `5` min and auto-wakes |
| **Large ZIP Storage (>4.0 MiB)** | Vercel Blob (`private` store, optional) | Vercel Blob global store | `1 GB` storage/mo, `10 GB` egress/mo, `10,000` simple ops/mo, `2,000` advanced ops/mo (never auto-billed on Hobby) |
| **CI/CD & Repo** | GitHub Public Repo + GitHub Actions | GitHub-hosted Ubuntu runners | Free unlimited minutes for public repositories; weekly Dependabot security PRs |

---

## 2. Database Setup (Neon or Supabase PostgreSQL in Mumbai `ap-south-1`)

### Option A: Supabase Free Plan (Already Linked on Vercel)
1. In the **Supabase Dashboard** or Vercel Marketplace integration (`icfg_w9WaHNfPFbCt2tu1RfkjwBGi`), ensure the database project region is set to **South Asia (Mumbai) `ap-south-1`**.
2. Verify that Vercel injected pooled PostgreSQL environment variables (`DATABASE_POSTGRES_URL` and `DATABASE_POSTGRES_URL_NON_POOLING`) into the **`multicloud-decision-engine-api`** project.
3. Alternatively, copy the **Transaction Pooler (port `6543`)** or **Session Pooler** URI into `DATABASE_URL` with `?sslmode=require`.
4. Note: `backend/app/db/base.py` automatically normalizes `postgres://` -> `postgresql+pg8000://`, strips unsupported `pgbouncer`/`supa`/`sslmode` query args, attaches `ssl_context`, and uses SQLAlchemy `NullPool` when `VERCEL=1`.
5. Remember: Supabase Free tier **pauses after 7 consecutive days of inactivity** and must be manually unpaused in the Supabase dashboard.

### Option B: Neon Serverless PostgreSQL Free Tier (Recommended for Auto-Wake)
1. Create a free project in **Neon** selecting **AWS Asia Pacific (Mumbai) `ap-south-1`**.
2. Copy the **Pooled connection string** (`ep-*-pooler.ap-south-1.aws.neon.tech/...?sslmode=require`).
3. Set it as `DATABASE_URL` in the backend Vercel project (`Production` and `Preview`).
4. Note: Neon computes scale to zero after 5 minutes of inactivity and auto-wake on the next request (~500 ms) without locking the project after 7 days.

### Schema Initialization & Migrations
- On startup / first request, `backend/app/db/migrations.py` (`ensure_initialized`) runs `Base.metadata.create_all` and `_apply_additive_migrations` idempotently (including pre-Phase-1 `users` columns, `auth_sessions`, `pending_blob_uploads`, `rate_limit_counters`, and `ix_projects_user_id`), and seeds the 3 providers, 9 regions, curated services, capabilities, and fixture price records.
- Reference PostgreSQL DDL is maintained in [docs/DATABASE_SCHEMA.sql](DATABASE_SCHEMA.sql).

---

## 3. Backend Deployment (`multicloud-decision-engine-api`)

1. Connect your Vercel project to the repository with **Root Directory** = `backend` and **Framework Preset** = `FastAPI` (Python `3.12` via `backend/.python-version`).
2. `backend/vercel.json` pins serverless execution to **Mumbai (`bom1`)**, and `backend/.vercelignore` excludes `tests/`, `.venv/`, and local SQLite artifacts from the function bundle.
3. Configure **Backend Environment Variables** (Production & Preview):

| Variable | Required? | Environment Scope | Example / Value |
|---|---|---|---|
| `APP_ENV` | **Required** | Production | `production` |
| `DATABASE_URL` (or `DATABASE_POSTGRES_URL`) | **Required** | Production, Preview | Pooled PostgreSQL URL (`?sslmode=require`) |
| `CORS_ORIGINS` | **Required** | Production, Preview | `https://multicloud-decision-engine-web.vercel.app` (exact HTTPS origin; no `*` or `http://localhost` in prod) |
| `SESSION_TTL_HOURS` | Optional | All | `24` (default) |
| `DEMO_SESSION_TTL_HOURS` | Optional | All | `12` (default) |
| `AUTH_RATE_LIMIT_PER_MINUTE` | Optional | All | `20` (default) |
| `DEMO_RATE_LIMIT_PER_MINUTE` | Optional | All | `15` (default) |
| `WRITE_RATE_LIMIT_PER_MINUTE` | Optional | All | `60` (default) |
| `RATE_LIMIT_ENABLED` | Optional | All | `true` (default; DB-backed via `rate_limit_counters`) |
| `BLOB_READ_WRITE_TOKEN` | Optional | Production, Preview | Vercel Blob RW token (enables `>4.0` MiB up to `50` MB uploads) |
| `BLOB_ACCESS_MODE` | Optional | Production, Preview | `private` (must match the Blob store access setting) |
| `BLOB_TOKEN_TTL_SECONDS` | Optional | Production, Preview | `300` (default) |
| `GITHUB_READONLY_TOKEN` | Optional | Production, Preview | Narrow read-only public GitHub PAT for rate-limit headroom |
| `MAX_ZIP_MB_SERVERLESS` | Optional | All | `4.0` (reserves multipart headroom below Vercel's 4.5 MB cap) |
| `ALLOW_EPHEMERAL_SQLITE_ON_VERCEL` | Do not set in prod | — | Leave unset (`false`) so misconfigured DB fails closed (`503`) |

---

## 4. Optional Vercel Blob Setup (`private` Store)

1. In the Vercel Dashboard for **`multicloud-decision-engine-api`**, navigate to **Storage → Create Database → Blob**.
2. Choose **Private** access mode (recommended so uploaded source archives are never publicly exposed on the CDN).
3. Connect the store to `multicloud-decision-engine-api` (`Production` and `Preview`). Vercel automatically injects `BLOB_READ_WRITE_TOKEN`.
4. Ensure `BLOB_ACCESS_MODE=private` (the application default) matches the store setting.
5. **Never** add `BLOB_READ_WRITE_TOKEN` to `frontend/` or any `VITE_*` variable; the frontend requests short-lived path-pinned client tokens from `/v1/projects/{id}/uploads/blob-token`.

---

## 5. Frontend Deployment (`multicloud-decision-engine-web`)

1. Connect a separate Vercel project to the same repository with **Root Directory** = `frontend`, **Framework Preset** = `Vite`, **Build Command** = `npm run build`, **Output Directory** = `dist`.
2. `frontend/vercel.json` configures SPA fallback rewrites (`/(.*) -> /index.html`) and response security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).
3. Configure **Frontend Environment Variables**:

| Variable | Required? | Example / Value |
|---|---|---|
| `VITE_API_BASE_URL` | **Required** | `https://multicloud-decision-engine-api.vercel.app` |
| `VITE_APP_ENV` | Optional | `DEMO / VERCEL` |

> **Security Warning:** Never place database URLs, GitHub PATs, Blob tokens, or private keys inside any `VITE_*` variable — Vite bundles them into public client JavaScript.

---

## 6. Continuous Integration Setup (GitHub Actions)

1. Push the committed Phase 1 & 1.5 changes to `main` (or open a pull request).
2. Verify all four GitHub Actions jobs in `.github/workflows/ci.yml` pass with least-privilege `contents: read`:
   - `backend`: Python 3.12, `ruff check .`, `pytest` + `--cov=app --cov-fail-under=80`, `pip-audit -r requirements.txt`
   - `backend-postgres`: isolated `postgres:16-alpine` service running real `pg8000` migrations & lifecycle tests
   - `frontend`: Node 22 LTS, `npm ci`, `npx tsc -b --noEmit`, `npm test`, `npm run build`, `npm audit --audit-level=high`
   - `security-and-terraform`: Gitleaks scan (`.gitleaks.toml`), `terraform fmt -check`, and isolated `terraform init -backend=false && terraform validate` across all 4 static patterns and 4 generated bundles (never `plan` or `apply`).
