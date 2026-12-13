# Multi-Cloud Decision Engine: An Explainable Cloud Architecture Recommendation and Optimization Platform

**Project ID:** `28_CSAI_4A_14` · **Institution:** Pranveer Singh Institute of Technology, Kanpur  
**Department:** Computer Science and Engineering (Artificial Intelligence).

> **Important Scope Notice:** This application is a rule-based **decision-support and review artifact generator**. It never executes imported source code, does not accept AWS/Azure/GCP credentials, and never deploys infrastructure or runs `terraform plan` / `terraform apply`.

---

## Architecture Overview

- **Frontend (`frontend/`):** React 18 + TypeScript + Vite + Tailwind CSS + React Router + React Flow (`@xyflow/react`) for 2D architecture editing + Three.js for synchronized 3D topology visualization + Recharts for comparison charts + `@vercel/blob/client` for large serverless ZIP uploads.
- **Backend (`backend/`):** Python 3.12+ / FastAPI + Pydantic v2 + SQLAlchemy 2.0 (`pg8000` for PostgreSQL in production/Vercel, local SQLite only for local development).
- **Documentation Map:**
  - Architecture & Module Boundaries: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
  - API & Security Reference: [docs/API_AND_SECURITY.md](docs/API_AND_SECURITY.md)
  - Deployment Guide (Free Tier / Mumbai `bom1`): [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md)
  - Production Verification Runbook: [docs/PRODUCTION_VERIFICATION.md](docs/PRODUCTION_VERIFICATION.md)
  - Troubleshooting Guide: [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)
  - PostgreSQL DDL Reference: [docs/DATABASE_SCHEMA.sql](docs/DATABASE_SCHEMA.sql)
  - Proposed Evaluation Protocol: [docs/EVALUATION_PLAN.md](docs/EVALUATION_PLAN.md)
- **Core Pipeline:**
  1. **Authentication & Ownership Isolation:** PBKDF2-HMAC-SHA256 user accounts (`POST /v1/auth/register`, `POST /v1/auth/login`), expiring/revocable CSPRNG bearer sessions, shared PostgreSQL/SQLite database-backed rate limiting (`rate_limit_counters`), fail-closed production CORS, and isolated guest demo workspaces (`POST /v1/auth/demo` + `POST /v1/demo/load`). All workspace APIs enforce strict per-user ownership (`403 FORBIDDEN`).
  2. **Frontend Code Splitting & Performance:** Route-level `React.lazy`/`Suspense` splitting and lazy loading for 2D (`@xyflow/react`) and 3D (`three`) graph components keep the initial bundle compact while preserving responsive desktop and mobile UX.
  3. **Import Gateway & Vercel Blob Support:** Sample repository fixture, bounded read-only GitHub inspection, safe ZIP inspection (`50` MB direct locally; `4.0` MiB direct serverless headroom under Vercel's `4.5` MB limit plus short-lived server-signed Vercel Blob direct uploads up to `50` MB with SSRF URL pinning and `finally:` Blob deletion).
  4. **Static Analyzer:** Rule-based manifest/source detector (`static-rules-demo-1.0`) with automatic credential/key/token redaction (`[REDACTED_*]`) and explicit user confirmation controls.
  5. **Requirement Manager:** Immutable sequential `RequirementProfile` versions tracking provenance (`inferred`, `user-entered`, `demo-fixture`) and enforcing an explicit confirmation gate prior to ranking.
  6. **Decision Engine & Estimator:** Generates single-cloud and pairwise hybrid candidates (hard cap 2 providers); validates hard budgets (rejecting incomplete cost estimates), explicit encryption at rest/in transit & custom security controls, component vs serial composite architecture availability, and per-service region residency; produces normalized reproducible dimension scores (`totalScore == sum(weightedContribution)`) and consistent hybrid-margin explanations.
  7. **Shared Graph Serializer & Terraform Lab:** Produces one deterministic provider-neutral graph (`2D`, `3D`, and keyboard-accessible index), renders allowlisted Terraform templates (`single-aws-web-api`, `single-azure-web-api`, `single-gcp-web-api`, `hybrid-aws-gcp-web-api`) with static checks (+ optional isolated `terraform fmt -check`), and downloads review-only ZIP bundles via authenticated fetch requests.

---

## Local Setup & Run Commands

### Linux / macOS

1. **Backend setup and start:**
   ```bash
   cd backend
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements-dev.txt
   cp .env.example .env
   uvicorn app.main:app --reload --port 8000
   ```
2. **Frontend setup and start (new terminal):**
   ```bash
   cd frontend
   npm ci
   cp .env.example .env
   npm run dev
   ```
3. **Or run both concurrently (after installing dependencies):**
   ```bash
   ./scripts/dev.sh
   ```
   - Frontend: `http://localhost:5173`
   - Backend API & Swagger UI: `http://localhost:8000` and `http://localhost:8000/docs`

### Windows (PowerShell)

1. **Backend setup and start:**
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements-dev.txt
   copy .env.example .env
   uvicorn app.main:app --reload --port 8000
   ```
2. **Frontend setup and start (new PowerShell window):**
   ```powershell
   cd frontend
   npm ci
   copy .env.example .env
   npm run dev
   ```
3. **Or run both concurrently (after installing dependencies):**
   ```powershell
   .\scripts\dev.ps1
   ```

---

## Environment Variables & Storage Configuration

### Backend (`backend/.env`)
- `APP_ENV` — `development` | `preview` | `production` (production enables fail-closed HTTPS CORS checks).
- `DATABASE_URL` — Local dev defaults to `sqlite:///./data/demo.db`. In Vercel/production, **must** be set to an external pooled PostgreSQL URL (e.g., Neon or Supabase). Database schema & additive Phase 1 auth/upload columns initialize idempotently on first request (`app/db/migrations.py`).
- `CORS_ORIGINS` — Comma-separated origin allowlist (`http://localhost:5173,http://127.0.0.1:5173` locally; explicit `https://` frontend origin(s) required in production — wildcards are rejected).
- `SESSION_TTL_HOURS` / `DEMO_SESSION_TTL_HOURS` — Bearer session lifetimes (`24` / `12` hours default).
- `AUTH_RATE_LIMIT_PER_MINUTE` / `DEMO_RATE_LIMIT_PER_MINUTE` / `WRITE_RATE_LIMIT_PER_MINUTE` / `RATE_LIMIT_ENABLED` — Sliding-window rate limit controls.
- `GITHUB_READONLY_TOKEN` — Optional read-only GitHub PAT for API rate-limit headroom (never expose in `frontend/`).
- `BLOB_READ_WRITE_TOKEN` / `BLOB_ACCESS_MODE` / `BLOB_TOKEN_TTL_SECONDS` — Optional Vercel Blob read-write token (`private` default store mode, `300s` HMAC client-token TTL) enabling browser direct uploads up to `50` MB on serverless deployments. If unconfigured, the app reports availability truthfully and keeps direct uploads (`<= 4.0 MiB` on Vercel, `<= 50 MB` locally), GitHub imports, and isolated Sample Projects active.

### Frontend (`frontend/.env`)
- `VITE_API_BASE_URL` — Backend origin (`http://localhost:8000` locally; `https://<backend-project>.vercel.app` when deployed). Never place secrets, DB URLs, or tokens in `VITE_*` variables.
- `VITE_APP_ENV` — Optional display label (`DEMO / LOCAL` or `DEMO / VERCEL`).

---

## Verification, Linting & CI Commands

- **Backend lint, tests with coverage, and vulnerability audit:**
  ```bash
  cd backend
  .venv/bin/ruff check .
  .venv/bin/python -m pytest -v --cov=app --cov-report=term-missing
  .venv/bin/pip-audit -r requirements.txt
  ```
- **Frontend type-check, Vitest suite, build, and npm audit:**
  ```bash
  cd frontend
  npm ci
  npx tsc -b --noEmit
  npm test
  npm run build
  npm audit --audit-level=high
  ```
- **End-to-End Browser Verification (`scripts/e2e_playwright.py`):**
  Runs Chromium headless Playwright flows across desktop (`1440x900`) and mobile (`390x844`) viewports covering auth, isolated demo sessions, intake/ZIP upload, confirmation, scoring, 2D/3D studio, Terraform ZIP export, and project deletion.
- **GitHub Actions CI (`.github/workflows/ci.yml`) & Dependabot (`.github/dependabot.yml`):**
  Runs Python 3.12 Ruff + Pytest + 80% coverage gate + `pip-audit`, a dedicated `postgres:16-alpine` integration job (`pg8000` + additive migrations), Node 22 `npm ci` + `tsc` + Vitest + production build + `npm audit`, Gitleaks secret scanning (`.gitleaks.toml`), and isolated `terraform fmt -check` + `terraform init -backend=false && terraform validate` across both static templates and generated HCL bundles (never executing `terraform plan` or `apply`).

---

## Deploying to Vercel (Two Projects, One Repository, Free Tier)

See [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md) and [docs/PRODUCTION_VERIFICATION.md](docs/PRODUCTION_VERIFICATION.md) for the complete ₹0 India (`bom1` / `ap-south-1`) deployment guide and verification runbook. Deploy `frontend/` and `backend/` as **two independent Vercel projects**:

1. **`multicloud-decision-engine-api` (Backend):**
   - Root Directory: `backend`
   - Entrypoint: `backend/api/index.py` (exports `app` from `app/main.py`)
   - Region & exclusions configured in `backend/vercel.json` (`"regions": ["bom1"]`) and `backend/.vercelignore`
   - Python version: `3.12` (`backend/.python-version`)
   - Connect free-tier external PostgreSQL (Supabase or Neon in Mumbai `ap-south-1`) via `DATABASE_URL`
   - Set `APP_ENV=production` and `CORS_ORIGINS=https://<your-frontend-domain>`
   - Optionally connect a private Vercel Blob store (`BLOB_READ_WRITE_TOKEN` + `BLOB_ACCESS_MODE=private`)
   - Verify `GET https://<backend-project>.vercel.app/health` returns HTTP `200` and `"connected": true`

2. **`multicloud-decision-engine-web` (Frontend):**
   - Root Directory: `frontend`
   - Framework Preset: `Vite` (`npm run build`, output `dist`)
   - SPA rewrites and static security headers configured in `frontend/vercel.json`
   - Set `VITE_API_BASE_URL=https://<backend-project>.vercel.app` and `VITE_APP_ENV=DEMO / VERCEL`

---

## Known Limitations & Truthful Disclosures

- All pricing records are **illustrative demo fixtures** (`INR/month`, effective `2026-01-15`), not live provider billing quotes or empirically validated cost benchmarks.
- Scoring weights (`30/25/15/15/10/5`) are **proposed editable parameters**, not calibrated or literature-derived empirical weights.
- The curated catalogue models six representative capability roles across AWS, Azure, and GCP and does not claim full multi-cloud service parity.
- Where the `terraform` CLI binary is absent (including Vercel serverless runtimes), validation explicitly reports `"Static template checks only — Terraform CLI validation not run."`
- Vercel Blob direct uploads require live Vercel deployment credentials (`BLOB_READ_WRITE_TOKEN`) for end-to-end CDN round-trip verification; locally, the protocol and cleanup are verified via automated mocked-HTTP integration tests.
- Literature synthesis is framed as a traditional narrative review of 25 peer-reviewed papers (not a systematic review), and evaluation targets remain proposed rather than claimed empirical measurements.
