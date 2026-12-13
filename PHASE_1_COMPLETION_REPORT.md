# Phase 1 — Correctness and Security Completion Report

**Project:** Multi-Cloud Decision Engine: An Explainable Cloud Architecture Recommendation and Optimization Platform (`28_CSAI_4A_14`)  
**Repository:** `Multi-Cloud-Decision-Engine` (`main` branch)  
**Scope:** Phase 1 — Correctness, Authentication & Isolation, Vercel Blob Uploads, CI/CD, Error Resolution, Database Safety, and Documentation

---

## 1. Executive Summary

Phase 1 hardening and correctness implementation has been completed across the FastAPI backend, React/TypeScript frontend, SQLAlchemy database layer, Terraform review templates, CI/CD workflows, and repository documentation. Key Phase 1 deliverables now verified locally include:

- **Decision Engine Hard-Constraint & Scoring Correctness (`backend/app/services/engine.py`):** Rejected incomplete/unknown cost estimates under hard budgets, enforced explicit encryption-at-rest/in-transit and unknown custom security capability checks, distinguished component SLAs from serial composite architecture availability, enforced per-service region restrictions, eliminated negative hybrid-margin ranking contradictions, and preserved deterministic weighted scoring invariants.
- **Authentication, Session Security & Strict User Isolation (`backend/app/services/auth.py`, `backend/app/core/security.py`, `frontend/src/pages/AuthPage.tsx`):** Replaced unauthenticated workspace access and shared global demo state with PBKDF2-HMAC-SHA256 credential hashing, expiring/revocable opaque CSPRNG bearer sessions, sliding-window rate limiting, fail-closed production CORS, strict ownership enforcement (`403 FORBIDDEN`) across all workspace APIs, and isolated per-visitor demo sessions (`usr_demo_*` / `demo-*`).
- **Complete Vercel Blob Upload Protocol & Safe Bounded Intake (`backend/app/services/blob_storage.py`, `backend/app/routers/uploads.py`, `frontend/src/pages/ProjectIntakePage.tsx`):** Implemented official `@vercel/blob/client` short-lived HMAC-signed upload authorization, lowered direct serverless multipart ZIP cap to `4.0` MiB for safe headroom under Vercel's `4.5` MB limit, pinned download verification to canonical store URLs (`follow_redirects=False`), guaranteed temporary Blob deletion in `finally:`, and provided truthful fallbacks when `BLOB_READ_WRITE_TOKEN` is unconfigured.
- **CI/CD & Automated Verification (`.github/workflows/ci.yml`, `.github/dependabot.yml`):** Configured least-privilege GitHub Actions workflows for Python 3.12 (`ruff`, `pytest`, coverage, `pip-audit`), Node 22 LTS (`npm ci`, `tsc`, `vitest`, `vite build`, `npm audit`), Gitleaks secret scanning, and isolated `terraform fmt -check` / `validate` (without `plan`/`apply`), plus Dependabot schedules.

---

## 2. Bugs Discovered

1. **Hard Budget Bypass on Incomplete Estimates (`backend/app/services/engine.py`):** Hybrid candidates (and single-cloud candidates with missing fixture price records) could pass `budgetIsHardConstraint=True` whenever their partial modeled subtotal fell below `monthlyBudgetINR`.
2. **Permissive Handling of Encryption & Unknown Custom Security Capabilities (`backend/app/services/engine.py`):** Non-standard security requirements were not systematically validated or rejected, and `encryption-at-rest` / `encryption-in-transit` needed explicit tri-state validation (`True` vs `False` vs `None`/unknown) including hybrid cross-cloud transit encryption checks.
3. **Component SLA Conflated with Architecture Availability & Silent Missing SLAs (`backend/app/services/engine.py`):** Hard availability checks needed to distinguish individual service SLAs from serial composite architecture availability and reject missing/invalid SLA metadata (`AVAILABILITY_UNKNOWN`) rather than silently passing.
4. **Missing Per-Service Region Restriction Validation & Unsafe Dict/Iterator Lookups (`backend/app/services/engine.py`):** `_select_region_for_service` needed explicit checking of `service.attributes_json["regions"]`, and blueprint resolution needed safe guards against missing providers, missing services, role mismatches, or missing `"compute"` assignments.
5. **Contradictory Hybrid-Margin Ranking Explanations (`backend/app/services/engine.py`):** When `hybridMarginThreshold` caused a single-cloud candidate to retain `#1` above higher-scoring hybrid candidate(s), ranking text could emit negative lead phrasing (e.g., `"by -X pts"`), and `rankingChanged` did not handle transitions from a prior top candidate to zero feasible candidates.
6. **Unauthenticated Workspace & Shared Global Demo State (`backend/app/routers/*`, `frontend/`):** Prior project, intake, profile, recommendation, graph, and artifact endpoints lacked bearer authentication, user isolation, rate limiting, and session expiration/revocation; `/v1/demo/load` mutated a shared global `demo-project-001` record.
7. **Incomplete Vercel Blob Upload Endpoint (`backend/app/routers/uploads.py`, `frontend/`):** `/v1/uploads/blob-token` only returned status metadata without upload initialization, scoped HMAC token generation, SSRF-protected ingestion, temporary Blob cleanup, upload progress indicators, cancellation, or retry UI.
8. **Frontend & Template Defects:**
   - `CompareArchitecturesPage.tsx`: substring cost bucketing (`"app"`) risked double-counting or misclassifying `"Container Apps"` vs `"App Gateway"`, and `ResponsiveContainer` lacked explicit `minWidth`/`minHeight`.
   - `ArchitectureStudioPage.tsx`: graph API failures left the loading skeleton active indefinitely because no `graphError` state existed.
   - `TerraformLabPage.tsx`: switching `effectiveArchId` kept stale generated artifact state from the previous architecture, and `<a href=... download>` could not send `Authorization: Bearer` headers.
   - `Architecture3DView.tsx`: Three.js geometries, materials, and grid helpers were not disposed on unmount.
   - `RequirementReviewPage.tsx`: numeric inputs used `|| fallback` coercions without explicit `Number.isFinite` clamping.
   - `terraform-templates/patterns/single-aws-web-api/main.tf`: spacing mismatch on `aws_db_instance.postgres` attributes.
   - Frontend dependencies contained npm security advisories in `vitest` (`tinypool`, `@vitest/mocker`) and `zod` (via `@vercel/blob` -> `@vercel/oidc`).

---

## 3. Bugs Fixed

- Updated `backend/app/services/engine.py` (`generate_recommendations`, `_select_region_for_service`, `_compute_availability_metrics`, `_compute_cost_estimate`, `_evaluate_hard_constraints`, `_score_candidate`) to enforce every hard-constraint invariant, safe catalogue/workload handling, and consistent positive-margin ranking explanations.
- Updated `backend/app/services/requirements.py` (`serialize_profile`) and `backend/app/schemas/domain.py` (`ScoringWeights`, `WorkloadSpec`, whitespace validators) to guard against all-zero weights, duplicate capabilities, blank names/labels, and corrupted persisted requirement JSON.
- Updated `backend/app/services/graph.py` (`serialize_architecture`, `build_architecture_graph`) to sort nodes (`ROLE_ORDER`) and edges (`EDGE_ORDER`) deterministically.
- Updated `backend/app/services/intake.py` (`inspect_zip_bytes`, `fetch_github_readonly`) to enforce ZIP bomb pre-decompression totals, encrypted archive rejection (`ENCRYPTED_ARCHIVE_REJECTED`), corrupt ZIP exception handling, GitHub branch validation regex, and `follow_redirects=False` streaming reads.
- Updated `backend/app/services/terraform.py` and `terraform-templates/patterns/single-aws-web-api/main.tf` to fix region collection before validation and HCL alignment.
- Updated `frontend/src/pages/CompareArchitecturesPage.tsx`, `ArchitectureStudioPage.tsx`, `TerraformLabPage.tsx`, `RequirementReviewPage.tsx`, `ProjectIntakePage.tsx`, and `frontend/src/components/Architecture3DView.tsx` to resolve state, error-boundary, download-auth, clamping, Recharts sizing, and GPU disposal bugs.
- Updated `frontend/package.json` (`@vercel/blob@^2.9.0`, `vitest@^5.1.2`, `"overrides": { "zod": ">=4.6.6" }`) and `frontend/src/test/{setup.ts,vitest-jest-dom.d.ts}` to clear all npm vulnerabilities and align TypeScript types with Vitest 5.

---

## 4. Security Improvements

- **Credential Storage & Sessions (`backend/app/core/security.py`, `backend/app/services/auth.py`, `backend/app/routers/auth.py`):**
  - Passwords hashed with `pbkdf2_sha256` (`600,000` iterations, `16`-byte CSPRNG salt) and verified with constant-time `hmac.compare_digest` + dummy-hash timing mitigation.
  - Opaque CSPRNG bearer tokens (`mcde_ses_*`) stored solely as SHA-256 digests in `auth_sessions` with `SESSION_TTL_HOURS=24` (`DEMO_SESSION_TTL_HOURS=12`), automatic `as_utc` expiry enforcement, and instant revocation via `POST /v1/auth/logout`.
- **Ownership & Cross-User Isolation (`backend/app/services/auth.py`, `backend/app/routers/*.py`):** Every project, import, finding, profile, recommendation, architecture graph, Blob upload session, and Terraform artifact endpoint enforces caller ownership (`403 FORBIDDEN`) even when resource IDs are known.
- **Rate Limiting & HTTP Hardening (`backend/app/core/rate_limit.py`, `backend/app/main.py`, `backend/app/core/config.py`, `frontend/vercel.json`):**
  - Thread-safe sliding-window rate limiter on auth (`20/min`), demo (`15/min`), and write/upload (`60/min`) routes returning `429 RATE_LIMIT_EXCEEDED` with `Retry-After`.
  - Fail-closed production `CORS_ORIGINS` rejecting wildcards (`*`) and plain `http://` origins.
  - Security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Cache-Control: no-store`).
- **SSRF & Archive Safety (`backend/app/services/blob_storage.py`, `backend/app/services/intake.py`):** Canonical HTTPS store host validation (`validate_blob_url_for_upload`), `follow_redirects=False`, pre-decompression ZIP bomb ceiling, control-byte/traversal/symlink/encrypted checks, log/error secret sanitization (`sanitize_log_text`), and guaranteed `delete_blob_object` cleanup in `finally:`.
- **Safe Database Schema Upgrades (`backend/app/db/migrations.py`):** Additive `ALTER TABLE users ADD COLUMN ...` migrations compatible with SQLite and PostgreSQL (`TIMESTAMPTZ` / `BOOLEAN`) preserving legacy records without destructive resets.

---

## 5. New Features Implemented

- User registration (`POST /v1/auth/register`), login (`POST /v1/auth/login`), session introspection (`GET /v1/auth/me`), and logout (`POST /v1/auth/logout`).
- Isolated visitor demo sessions (`POST /v1/auth/demo` + scoped `POST /v1/demo/load`).
- Frontend access control screens and workspace integration (`frontend/src/pages/AuthPage.tsx`, `frontend/src/components/AuthGate.tsx`, header session menu + sign-out in `AppShell.tsx`, authenticated Blob ZIP artifact download).
- End-to-end Vercel Blob upload authorization, client token signing, progress bar (`percentage`, `loaded/total`, stage label), abort control, error alert + Retry button, and immediate post-ingest Blob deletion (`blob-init`, `blob-token`, `blob-ingest`).
- GitHub Actions CI pipeline (`.github/workflows/ci.yml`), Dependabot configuration (`.github/dependabot.yml`), and narrowly scoped Gitleaks configuration (`.gitleaks.toml`).

---

## 6. Modified and Newly Created Files

### Modified Files
- `.env.example`, `.gitignore`, `README.md`
- `backend/.env.example`, `backend/README.md`, `backend/pyproject.toml`, `backend/requirements-dev.txt`
- `backend/app/core/config.py`, `backend/app/core/errors.py`
- `backend/app/db/migrations.py`, `backend/app/db/models.py`, `backend/app/db/repository.py`
- `backend/app/main.py`
- `backend/app/routers/architectures.py`, `backend/app/routers/artifacts.py`, `backend/app/routers/projects.py`, `backend/app/routers/uploads.py`
- `backend/app/schemas/domain.py`
- `backend/app/services/engine.py`, `backend/app/services/graph.py`, `backend/app/services/intake.py`, `backend/app/services/requirements.py`, `backend/app/services/terraform.py`
- `backend/tests/conftest.py`, `backend/tests/test_engine_and_constraints.py`, `backend/tests/test_graph_terraform_and_lifecycle.py`, `backend/tests/test_intake_and_analyzer.py`
- `docs/ARCHITECTURE.md`, `docs/DATABASE_SCHEMA.sql`, `docs/EVALUATION_PLAN.md`
- `frontend/package.json`, `frontend/package-lock.json`, `frontend/tsconfig.app.json`, `frontend/vercel.json`
- `frontend/src/App.tsx`, `frontend/src/components/AppShell.tsx`, `frontend/src/components/Architecture3DView.tsx`, `frontend/src/context/WorkspaceContext.tsx`, `frontend/src/lib/api.ts`
- `frontend/src/pages/ArchitectureStudioPage.tsx`, `frontend/src/pages/CompareArchitecturesPage.tsx`, `frontend/src/pages/ProjectIntakePage.tsx`, `frontend/src/pages/RequirementReviewPage.tsx`, `frontend/src/pages/TerraformLabPage.tsx`
- `frontend/src/test/setup.ts`, `frontend/src/test/app.test.tsx`, `frontend/src/types/domain.ts`
- `terraform-templates/patterns/single-aws-web-api/main.tf`

### Newly Created Files
- `.github/workflows/ci.yml`, `.github/dependabot.yml`, `.gitleaks.toml`
- `backend/app/core/rate_limit.py`, `backend/app/core/security.py`
- `backend/app/routers/auth.py`
- `backend/app/services/auth.py`, `backend/app/services/blob_storage.py`
- `backend/tests/test_auth_and_isolation.py`, `backend/tests/test_blob_upload_and_intake.py`, `backend/tests/test_engine_regressions.py`
- `docs/API_AND_SECURITY.md`
- `frontend/src/components/AuthGate.tsx`, `frontend/src/pages/AuthPage.tsx`, `frontend/src/test/vitest-jest-dom.d.ts`
- `PHASE_1_COMPLETION_REPORT.md`

---

## 7. Actual Test Execution Results

All local checks were executed after the final implementation edits:

| Check | Command | Observed Result |
|---|---|---|
| **Backend Ruff Lint** | `cd backend && .venv/bin/ruff check .` | `All checks passed!` (0 errors) |
| **Backend Pytest + Coverage** | `cd backend && .venv/bin/python -m pytest -v --cov=app --cov-report=term-missing` | `29 passed, 1 warning in 5.88s` (`2588` statements, `330` missed, `87%` total coverage) |
| **Backend Dependency Audit** | `cd backend && .venv/bin/pip-audit -r requirements.txt` | `No known vulnerabilities found` |
| **Frontend Clean Install & Audit** | `cd frontend && npm ci && npm audit --audit-level=high` | `added 303 packages, and audited 304 packages`, `found 0 vulnerabilities` |
| **Frontend TypeScript Check** | `cd frontend && npx tsc -b --noEmit` | Passed (`0` TypeScript errors) |
| **Frontend Vitest Suite** | `cd frontend && npm test` | `1 passed (1)` test file, `12 passed (12)` tests in `2.68s` (`src/test/app.test.tsx`) |
| **PostgreSQL DDL Compilation** | `CreateTable(table).compile(dialect=postgresql.dialect())` via `pg8000 1.31.8` | Verified clean compilation for all `21` SQLAlchemy tables |
| **Live `uvicorn` HTTP E2E Flow** | Live `uvicorn app.main:app` + `httpx` full workflow (`register -> demo isolation -> project create -> ZIP upload -> confirm -> recommend -> graph -> terraform -> ZIP download -> delete -> logout`) | `Live uvicorn HTTP E2E flow passed cleanly!` |
| **Live `vite preview` HTTP Check** | `npx vite preview --host 127.0.0.1 --port 14173` | `Live Vite preview HTTP 200 verified cleanly!` |

*(Note: Live HTTP tests for Vercel Blob CDN storage and GitHub Actions workflow execution use mocked `httpx`/`@vercel/blob/client` transports locally because external Vercel Blob credentials and remote runner execution require deployed credentials/GitHub CI trigger.)*

---

## 8. Build Results

- **Frontend Production Build (`cd frontend && npm run build`):**
  - `tsc -b && vite build` succeeded cleanly in `4.40s` (`2165 modules transformed`).
  - Generated chunks:
    - `dist/index.html` — `1.17 kB` (gzip `0.55 kB`)
    - `dist/assets/index-D1w4Konm.css` — `47.77 kB` (gzip `8.18 kB`)
    - `dist/assets/flow_vendor-6AUDVxTj.js` — `175.96 kB` (gzip `55.99 kB`)
    - `dist/assets/react_vendor-B2ph2Hr9.js` — `182.82 kB` (gzip `60.22 kB`)
    - `dist/assets/index-BLxJxRsp.js` — `291.99 kB` (gzip `75.23 kB`)
    - `dist/assets/charts_vendor-XtpoJ0vn.js` — `397.64 kB` (gzip `109.19 kB`)
    - `dist/assets/three_vendor-DAhDG_JC.js` — `486.19 kB` (gzip `121.58 kB`)

---

## 9. Deployment Configuration Requirements

1. **Backend Vercel Project (`backend/` Root Directory):**
   - Set `APP_ENV=production`
   - Set `DATABASE_URL` to a pooled PostgreSQL connection string (Neon or Supabase via Vercel Marketplace)
   - Set `CORS_ORIGINS` strictly to the exact HTTPS frontend origin (e.g., `https://<frontend-domain>.vercel.app`)
   - Optionally set `BLOB_READ_WRITE_TOKEN` + matching `BLOB_ACCESS_MODE` (`private` recommended default) to enable >`4.0` MiB (up to `50` MB) direct Blob uploads
   - Optionally set `GITHUB_READONLY_TOKEN` for higher GitHub API rate-limit quota
2. **Frontend Vercel Project (`frontend/` Root Directory):**
   - Set `VITE_API_BASE_URL=https://<backend-domain>.vercel.app`
   - Set `VITE_APP_ENV=DEMO / VERCEL`
   - Do **not** configure secrets, tokens, or database URLs in `VITE_*` variables.

---

## 10. Remaining Limitations

- **External Infrastructure Not Verified Live:** Neither a live PostgreSQL instance (Neon/Supabase), live Vercel Blob CDN store (`BLOB_READ_WRITE_TOKEN`), nor live GitHub Actions runner execution was connected during this local environment session.
- **Terraform CLI Locally Unavailable:** `terraform` binary is absent on the local host PATH, so local `terraform fmt -check` and `terraform validate` could not execute locally (configured in `.github/workflows/ci.yml` for GitHub-hosted runners).
- **Synthetic & Heuristic Boundaries Retained by Design:** Pricing rates (effective `2026-01-15`, INR fixtures), default criteria weights (`30/25/15/15/10/5`), and six-role catalogue models remain illustrative decision-support fixtures rather than live cloud provider quotes or empirically calibrated benchmarks.
- **In-Memory Rate Limiter on Serverless:** `SlidingWindowRateLimiter` protects single-process instances effectively; horizontal multi-instance serverless rate limiting across cold containers is a natural Phase 2 enhancement (e.g., Redis/Upstash backing store).

---

## 11. Final Phase 1 Completion Status

**Status: COMPLETE (Local Implementation, Testing, Builds, Security Hardening, CI Workflows, and Documentation Verified).**  
External environment verification (live PostgreSQL connection on Neon/Supabase, live Vercel Blob store upload/delete against Vercel CDN, and live GitHub Actions workflow execution on push/PR) is cleanly documented and ready for deployment wiring.

---

## 12. Recommended Next Steps for Phase 2

1. Connect external PostgreSQL (`DATABASE_URL`), Vercel Blob (`BLOB_READ_WRITE_TOKEN`), and push to GitHub to verify live CI runner (`backend`, `frontend`, `security-and-terraform`), live PostgreSQL initialization, and end-to-end Vercel Blob CDN round-trip.
2. Add distributed rate limiting (e.g., Upstash Redis store) and scheduled cleanup trigger if deployed with high concurrent multi-region serverless scaling.
3. Expand static analyzer framework detectors, curated service catalogue depth, multi-AZ/multi-region HA topology blueprints, and optional email verification/password reset workflows.
