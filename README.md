# Multi-Cloud Decision Engine: An Explainable Cloud Architecture Recommendation and Optimization Platform

**Project ID:** `28_CSAI_4A_14` · **Institution:** Pranveer Singh Institute of Technology, Kanpur  
**Department:** Computer Science and Engineering (Artificial Intelligence) · **Supervisor:** Dr. Vipin Kumar Jaiswal

> **Important Scope Notice:** This application is a rule-based **decision-support and review artifact generator**. It never executes imported source code, does not accept AWS/Azure/GCP credentials, and never deploys infrastructure or runs `terraform plan` / `terraform apply`.

---

## Architecture Overview

- **Frontend (`frontend/`):** React + TypeScript + Vite + Tailwind CSS + React Router + React Flow (`@xyflow/react`) for 2D architecture editing + Three.js for synchronized 3D topology visualization + Recharts for comparison charts.
- **Backend (`backend/`):** Python FastAPI + Pydantic v2 + SQLAlchemy 2.0 (`pg8000` for PostgreSQL in production/Vercel, local SQLite only for local development).
- **Core Pipeline:**
  1. **Import Gateway:** Sample repository fixture, bounded read-only GitHub inspection, safe in-memory ZIP archive validator (path traversal rejection, symlink/special-file skipping, no nested archive expansion, 50 MB local / 4.5 MB Vercel direct cap), or manual workload intake.
  2. **Static Analyzer:** Rule-based manifest/source detector (`static-rules-demo-1.0`) with automatic credential/key/token redaction (`[REDACTED_SECRET]`) and explicit user confirmation controls.
  3. **Requirement Manager:** Versioned `RequirementProfile` records tracking provenance (`inferred`, `user-entered`, `demo-fixture`) and enforcing an explicit confirmation gate prior to candidate ranking.
  4. **Decision Engine & Estimator:** Generates single-cloud and pairwise hybrid candidates (hard cap 2 providers), applies hard feasibility predicates before weighted scoring (unknown values never silently pass mandatory checks), models synthetic INR cost fixtures (including hybrid cross-provider egress and flagging missing meters as `unknown`), and enforces a configurable hybrid lead margin threshold.
  5. **Shared Graph Serializer:** Outputs one provider-neutral graph (`nodes` with stable semantic IDs and `edges` with `crossesProviderBoundary`) consumed by 2D, 3D, and the keyboard-accessible Node/Edge table.
  6. **Terraform Lab:** Renders allowlisted templates (`single-aws-web-api`, `single-azure-web-api`, `single-gcp-web-api`, `hybrid-aws-gcp-web-api`) from regex/allowlist-validated inputs, runs static safety checks (plus optional isolated `terraform fmt -check` only when the binary exists), and exports a review-only ZIP bundle.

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
   npm install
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
   npm install
   copy .env.example .env
   npm run dev
   ```
3. **Or run both concurrently (after installing dependencies):**
   ```powershell
   .\scripts\dev.ps1
   ```

---

## Environment Variables

### Backend (`backend/.env`)
- `DATABASE_URL` — Local dev defaults to `sqlite:///./data/demo.db`. In Vercel/production, **must** be set to an external pooled PostgreSQL URL (e.g., Neon or Supabase via Vercel Marketplace).
- `CORS_ORIGINS` — Comma-separated origin allowlist (local default: `http://localhost:5173,http://127.0.0.1:5173`; set only your exact deployed frontend origin in production).
- `APP_ENV` — `development` | `preview` | `production`.
- `GITHUB_READONLY_TOKEN` — Optional read-only GitHub PAT for API rate-limit headroom (never expose in `frontend/`).
- `BLOB_READ_WRITE_TOKEN` — Optional Vercel Blob token if direct browser-to-object-storage upload is enabled for archives exceeding Vercel's 4.5 MB request body limit.

### Frontend (`frontend/.env`)
- `VITE_API_BASE_URL` — Backend origin (`http://localhost:8000` locally; `https://<backend-project>.vercel.app` when deployed). Never place secrets in `VITE_*` variables.
- `VITE_APP_ENV` — Optional display label (`DEMO / LOCAL` or `DEMO / VERCEL`).

---

## Test Commands

- **Backend unit & integration tests (Pytest):**
  ```bash
  cd backend
  .venv/bin/pytest -v
  ```
- **Frontend component & workflow tests (Vitest + React Testing Library):**
  ```bash
  cd frontend
  npm test
  ```
- **Frontend TypeScript check & production build:**
  ```bash
  cd frontend
  npm run build
  ```

---

## Deploying to Vercel (Two Projects, One Repository)

Deploy `frontend/` and `backend/` as **two independent Vercel projects** connected to this repository:

1. **`multicloud-decision-engine-api` (Backend):**
   - Root Directory: `backend`
   - Entrypoint: `backend/api/index.py` (exports `app` from `app/main.py`)
   - Python version: `3.12` (pinned in `backend/.python-version`)
   - Connect a PostgreSQL database (e.g., Neon or Supabase from the Vercel Marketplace) and set `DATABASE_URL`.
   - Set `CORS_ORIGINS` to your deployed frontend origin (e.g., `https://multicloud-decision-engine-web.vercel.app`).
   - Verify `GET https://<backend-project>.vercel.app/health` returns HTTP `200`.

2. **`multicloud-decision-engine-web` (Frontend):**
   - Root Directory: `frontend`
   - Framework Preset: `Vite` (`npm run build`, output `dist`)
   - SPA fallback rewrite configured in `frontend/vercel.json`
   - Set `VITE_API_BASE_URL` to your deployed backend origin (`https://<backend-project>.vercel.app`).

---

## Demo Limitations & Truthful Disclosures

- All pricing records are **illustrative demo fixtures** (`INR/month`, effective `2026-01-15`), not live provider billing quotes.
- Scoring weights (`30/25/15/15/10/5`) are **proposed editable parameters**, not calibrated or literature-derived weights.
- The curated catalogue models six representative capability roles across AWS, Azure, and GCP and does not claim complete service parity.
- Where `terraform` CLI is unavailable (including serverless environments), validation explicitly reports `"Static template checks only — Terraform CLI validation not run."`
- Vercel serverless functions enforce a 4.5 MB direct request-body limit; archives larger than 4.5 MB on Vercel require Vercel Blob direct upload (`BLOB_READ_WRITE_TOKEN`), while the bundled offline Sample Project requires zero credentials.
- Literature synthesis is framed as a traditional narrative review of 25 peer-reviewed papers (not a PRISMA/systematic review), and evaluation targets remain proposed rather than claimed empirical results.
