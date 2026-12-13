# Phase 1.5 — Final Verification, Deployment, and Production Readiness Report

**Project:** Multi-Cloud Decision Engine: An Explainable Cloud Architecture Recommendation and Optimization Platform (`28_CSAI_4A_14`)  
**Repository:** `https://github.com/prathamforgelab/Multi-Cloud-Decision-Engine` (`main` branch)  
**Target Environment:** India (`bom1` / Mumbai), Currency: INR, Budget: ₹0 Free-Tier Only

---

## 1. Executive Summary

Phase 1.5 independent verification, production hardening, performance optimization, Terraform/Gitleaks verification, Playwright desktop/mobile E2E verification, and free-tier deployment preparation are complete for all locally executable and read-only cloud inspection tasks.

Every locally executable quality, security, Terraform, and performance gate passed (`32 passed, 1 skipped` backend tests with `87.83%` application coverage in `5.36s`, `12/12` Vitest UI specs in `2.97s`, `0` TypeScript errors, `12.86s` Vite code-split build, `0` `pip-audit` and `npm audit` vulnerabilities, `0` Gitleaks secrets across repo and git history, `8/8` static and generated Terraform bundles passing BOTH `terraform fmt -check` AND `terraform init -backend=false && terraform validate` against `aws v5.100.0`, `azurerm v4.15.0`, and `google v6.50.0`, and `0` console/HTTP/overflow errors across `12.03s` Chromium Playwright desktop/mobile E2E tests).

Two external execution boundaries remain blocked locally by explicit safety constraints and host runtime scope:
1. **Unpublished Live Changes:** Phase 1 and Phase 1.5 code changes have not been pushed to GitHub or published to Vercel production because repository execution instructions prohibit pushing to GitHub or publishing production deployments without explicit user approval. Live Vercel inspection verified the existing pre-Phase-1 deployments (`multicloud-decision-engine-api.vercel.app` and `multicloud-decision-engine-web.vercel.app`) and confirmed a Supabase Free Plan database integration is already attached.
2. **External PostgreSQL Daemon Unavailability Locally:** No local PostgreSQL daemon or running Docker engine exists on this host (`TEST_POSTGRES_URL` is skipped locally and configured cleanly in `.github/workflows/ci.yml` via `postgres:16-alpine`).

---

## 2. Previous Phase 1 Claims Independently Verified

Each claim from `PHASE_1_COMPLETION_REPORT.md` was audited directly against source files and re-executed:

| Phase 1 Claim | Independent Verification Outcome |
|---|---|
| 29 backend tests passing | **Verified** initially (`29 passed`), expanded to **`32 passed, 1 skipped`** with DB persistence, concurrency, multi-instance rate limiting, and all-pattern Terraform coverage |
| 12 frontend Vitest specs passing | **Verified** (`12/12` passed cleanly) |
| 87% backend coverage reported | **Verified** (`87.15%`, raised to **`87.83%`** across `2,678` statements in `app/`) |
| Zero TypeScript errors & clean Vite build | **Verified** (`tsc -b --noEmit` -> `0` errors; `vite build` clean) |
| Zero known dependency vulnerabilities | **Verified** (`pip-audit -r requirements.txt` -> `No known vulnerabilities found`; `npm audit --audit-level=high` -> `found 0 vulnerabilities`) |
| Zero TODO/FIXME markers or plaintext credentials | **Verified** via ripgrep and Gitleaks `v8.21.2` scan |

---

## 3. Newly Discovered Issues

1. **In-Memory Rate Limiter Not Shared Across Serverless Instances (`backend/app/core/rate_limit.py`):** The Phase 1 `SlidingWindowRateLimiter` stored counters only in process memory, allowing separate serverless function containers or cold starts to bypass per-IP/per-user rate limits.
2. **N+1 & Duplicate Database Queries (`backend/app/db/repository.py`):** `get_project_detail` queried `profiles` and `architectures` twice (once via `get_project_summary` and again directly), and `serialize_architecture` executed 4 separate queries per candidate (`24` queries for 6 candidates); `list_projects` similarly ran per-project summary queries.
3. **Eager Frontend Bundle Loading (`frontend/src/App.tsx`, `ArchitectureStudioPage.tsx`, `WorkspaceContext.tsx`):** Route pages including `three` (`486 kB`), `recharts` (`397 kB`), and `@xyflow/react` (`176 kB`) loaded upfront in the entry bundle, and `WorkspaceContext` passed an un-memoized provider object.
4. **Missing Backend Vercel Mumbai Config & Bundle Exclusions:** `backend/` lacked `vercel.json` (defaulting Vercel deployments to `iad1` US-East instead of `bom1` Mumbai) and `.vercelignore` (leaving `tests/` and `.pytest_cache/` in serverless uploads).
5. **Gitleaks Allowlist Mismatch (`private-key` & `--no-git` Caches in `.gitleaks.toml`):** Local execution of Gitleaks `v8.21.2` showed `[[allowlists]]` missed the intentional synthetic PEM key fixture in `backend/tests/test_intake_and_analyzer.py` and compiled `__pycache__` bytecode under `--no-git`.
6. **Pre-Phase-1 Live Deployments & Missing Blob Store on Vercel:** Inspecting Vercel via MCP showed `multicloud-decision-engine-api` and `multicloud-decision-engine-web` still run pre-Phase-1 builds in `iad1` (`maxDirectZipMB: 4.5`), `APP_ENV` is not explicitly set on the backend, and `BLOB_READ_WRITE_TOKEN` is absent.
7. **Playwright E2E Missing Automated Browser Harness & Strict Mobile Selector Edge Case:** No browser E2E suite verified desktop/mobile viewports cleanly across all 20 workflow steps; a strict link text collision (`"Service Catalogue"` vs `"Browse Service Catalogue →"`) was uncovered and handled via exact selector scoping.
8. **Deprecated `require_ssl` Argument in GCP Terraform Configuration (`single-gcp-web-api`):** Running `terraform init -backend=false && terraform validate` against `hashicorp/google v6.50.0` (`~> 6.10`) revealed `Error: Unsupported argument` on `require_ssl = true` inside `google_sql_database_instance.postgres` in both `terraform-templates/patterns/single-gcp-web-api/main.tf` and `_render_gcp_files` in `backend/app/services/terraform.py`.

---

## 4. All Fixes Implemented

1. **Database-Backed Shared Serverless Rate Limiter:**
   - Added `RateLimitCounter` (`rate_limit_counters` table in [models.py](backend/app/db/models.py) and [DATABASE_SCHEMA.sql](docs/DATABASE_SCHEMA.sql)) and atomic `ON CONFLICT ... DO UPDATE ... RETURNING` counters in [rate_limit.py](backend/app/core/rate_limit.py) supporting both PostgreSQL (`pg8000`) and SQLite, plus stale counter pruning in [migrations.py](backend/app/db/migrations.py).
2. **Database Query Batching & Indexing:**
   - Added batched `serialize_architectures` (4 `IN`-queries total) and `list_project_summaries` (2 grouped queries) in [repository.py](backend/app/db/repository.py), removed duplicate queries in `get_project_detail`, added foreign-key indexes (`models.py`), `CREATE INDEX IF NOT EXISTS ix_projects_user_id` (`migrations.py`), and `timeout=10` for SQLite connections (`base.py`).
3. **Frontend Code Splitting & Provider Memoization:**
   - Converted secondary pages in [App.tsx](frontend/src/App.tsx) and `Architecture2DView` / `Architecture3DView` in [ArchitectureStudioPage.tsx](frontend/src/pages/ArchitectureStudioPage.tsx) to `React.lazy` + `Suspense`, and memoized context values via `useMemo` in [WorkspaceContext.tsx](frontend/src/context/WorkspaceContext.tsx).
   - Main entry chunk reduced from `291.99 kB` (`75.23 kB` gzip) to **`155.69 kB` (`43.88 kB` gzip)**.
4. **Mumbai `bom1` Vercel Config & Bundle Slimming:**
   - Created [backend/vercel.json](backend/vercel.json) (`"regions": ["bom1"]`, Hobby-compatible single region) and [backend/.vercelignore](backend/.vercelignore).
5. **CI/CD Postgres Integration, Fixed Gitleaks Rules & Terraform Expansion:**
   - Added `backend-postgres` (`postgres:16-alpine` service container) and dynamic generated HCL validation to [.github/workflows/ci.yml](.github/workflows/ci.yml).
   - Fixed [.gitleaks.toml](.gitleaks.toml) `[allowlist]` syntax and verified `no leaks found`.
   - Added all-pattern Terraform generation checks (`single-aws-web-api`, `single-azure-web-api`, `single-gcp-web-api`, `hybrid-aws-gcp-web-api`) to [test_graph_terraform_and_lifecycle.py](backend/tests/test_graph_terraform_and_lifecycle.py).
   - Added persistence, rollback, concurrency, multi-instance DB rate-limiting, and `TEST_POSTGRES_URL` tests in [test_postgres_and_concurrency.py](backend/tests/test_postgres_and_concurrency.py), plus Playwright desktop/mobile E2E script [scripts/e2e_playwright.py](scripts/e2e_playwright.py).
6. **GCP Terraform v6 Provider Schema Fix & 8/8 Validation:**
   - Replaced the removed `require_ssl = true` argument with `ssl_mode = "ENCRYPTED_ONLY"` (verified directly via `terraform providers schema -json` on `hashicorp/google v6.50.0`) in both [single-gcp-web-api/main.tf](terraform-templates/patterns/single-gcp-web-api/main.tf) and `_render_gcp_files` in [terraform.py](backend/app/services/terraform.py), added a Google v6 schema regression assertion in [test_graph_terraform_and_lifecycle.py](backend/tests/test_graph_terraform_and_lifecycle.py), and verified all 4 static patterns + all 4 generated HCL bundles pass `terraform fmt -check` and `terraform init -backend=false && terraform validate`.
   - Added inline SVG favicon in [frontend/index.html](frontend/index.html) and documented `TEST_POSTGRES_URL` in [backend/.env.example](backend/.env.example).

---

## 5. Modified and Newly Created Files

### Modified Files (Phase 1.5 Delta)
- `.github/workflows/ci.yml`, `.gitleaks.toml`, `README.md`, `backend/.env.example`, `backend/README.md`
- `backend/app/core/rate_limit.py`, `backend/app/db/base.py`, `backend/app/db/migrations.py`, `backend/app/db/models.py`, `backend/app/db/repository.py`, `backend/app/routers/projects.py`, `backend/app/services/terraform.py`
- `backend/tests/test_graph_terraform_and_lifecycle.py`
- `docs/API_AND_SECURITY.md`, `docs/ARCHITECTURE.md`, `docs/DATABASE_SCHEMA.sql`, `docs/EVALUATION_PLAN.md`
- `frontend/index.html`, `frontend/src/App.tsx`, `frontend/src/context/WorkspaceContext.tsx`, `frontend/src/pages/ArchitectureStudioPage.tsx`
- `terraform-templates/patterns/single-gcp-web-api/main.tf`

### Newly Created Files (Phase 1.5 Delta)
- `backend/vercel.json`, `backend/.vercelignore`
- `backend/tests/test_postgres_and_concurrency.py`
- `docs/DEPLOYMENT_GUIDE.md`, `docs/PRODUCTION_VERIFICATION.md`, `docs/TROUBLESHOOTING.md`
- `scripts/e2e_playwright.py`
- `PHASE_1_FINAL_VERIFICATION_REPORT.md`

*(See [PHASE_1_COMPLETION_REPORT.md](PHASE_1_COMPLETION_REPORT.md) for the complete baseline Phase 1 file inventory.)*

---

## 6. Backend Test Results

- **Lint (`.venv/bin/ruff check .`):** **PASS** — `All checks passed!` (`0` errors).
- **Pytest + Coverage (`.venv/bin/python -m pytest -v --cov=app --cov-report=term-missing --cov-fail-under=80`):** **PASS** (`32 passed, 1 skipped, 1 warning in 5.36s`):
  - `test_auth_and_isolation.py` — `8/8 passed`
  - `test_blob_upload_and_intake.py` — `4/4 passed`
  - `test_engine_and_constraints.py` — `3/3 passed`
  - `test_engine_regressions.py` — `5/5 passed`
  - `test_graph_terraform_and_lifecycle.py` — `3/3 passed`
  - `test_intake_and_analyzer.py` — `6/6 passed`
  - `test_postgres_and_concurrency.py` — `3/3` SQLite/multi-instance/rollback/concurrency passed; `1` skipped (`test_live_postgresql_pg8000_lifecycle_and_migrations`, skipped only when `TEST_POSTGRES_URL` is unset).
- **Coverage:** **`87.83%`** (`2,678` statements, `326` missed across `backend/app/`, exceeding the 80% CI gate).
- **Dependency Audit (`.venv/bin/pip-audit -r requirements.txt`):** **PASS** (`No known vulnerabilities found`, exit `0`).

---

## 7. Frontend Test Results

- **TypeScript Validation (`npx tsc -b --noEmit`):** **PASS** (`0` errors).
- **Vitest (`npm test`):** **PASS** — `12 passed (12)` across `src/test/app.test.tsx` (`2.97s`).
- **Production Build (`npm run build`):** **PASS** (`12.86s`, `2,166` modules transformed):
  - Entry chunk `dist/assets/index-U9cCK6TW.js`: **`155.69 kB` (`43.88 kB` gzip)**
  - On-demand lazy vendor chunks: `flow_vendor` `175.96 kB`, `charts_vendor` `397.64 kB`, `three_vendor` `486.19 kB`
  - Page chunks cleanly split (`Architecture3DView` `25.43 kB`, `RecommendationResultsPage` `17.57 kB`, `ProjectIntakePage` `16.13 kB`, `RequirementReviewPage` `15.83 kB`, etc.).
- **Dependency Audit (`npm audit --audit-level=high`):** **PASS** (`found 0 vulnerabilities`, exit `0`).

---

## 8. End-to-End Test Results

Executed live headless Chromium Playwright suite ([scripts/e2e_playwright.py](scripts/e2e_playwright.py)) against live `uvicorn` (`127.0.0.1:18766`) and built `vite preview` (`127.0.0.1:14174`):

- **Status:** **PASS** (`total_e2e_s: 12.03s`, `vite_build_s: 3.95s`, `console_errors: []`, `http_4xx_5xx: []`, `mobile_console_errors: []`, `mobile_http_4xx_5xx: []`).
- **Desktop (`1440x900`) Verified Flow:** Unauthenticated `/projects` gate -> `Load Demo Project` -> Intake -> Static Analysis -> Requirements Confirm -> Recommendations (`UNKNOWN_REQUIRES_REVIEW` visible) -> Weight Recalculate -> Compare Side-by-Side -> Architecture Studio (2D, 3D tab toggle, Accessible list) -> Terraform Lab (`Generate & Validate`, real `.zip` download verified) -> Public Catalogue/About + SPA reload -> Sign Out -> User Registration -> Custom Project Create -> ZIP Upload -> Project Delete Dialog.
- **Mobile (`390x844`) Verified Flow:** Drawer toggle navigation (`Open navigation menu`), Catalogue, Auth sign-in, and Projects list with `<= 4px` horizontal overflow across all tested screens.

---

## 9. PostgreSQL Verification Results

- **Status:** **PARTIAL — Local Verification PASS / Live External PostgreSQL Run BLOCKED**
- **Verified Locally:**
  - Compiled PostgreSQL DDL for all **`22` ORM tables** (`pg8000 1.31.8`) cleanly.
  - Verified `_normalize_db_url_and_args` against `postgresql://` and Supabase pooler URLs (`pgbouncer=true`, `supa=base-pooler.x`, `sslmode=require`/`verify-full`) with TLS `ssl_context`.
  - Verified database persistence across cold `create_app()` restarts, `IntegrityError` rollback recovery, concurrent `ThreadPoolExecutor` writes, multi-instance DB rate-limiting (`rate_limit_counters`), and additive pre-Phase-1 `users` migrations via SQLite tests.
- **Blocked Locally:** No local PostgreSQL daemon or Docker runtime is installed on this machine, and live Supabase production credentials were intentionally not touched without user approval. CI (`backend-postgres` job with `postgres:16-alpine`) is configured to run `test_live_postgresql_pg8000_lifecycle_and_migrations` on push.

---

## 10. Vercel Deployment Results

Read-only inspection via Vercel MCP (`pratham-stack-coder`, team `team_8pUx5JBlHUx1nWWdl7snzsLQ`, **Hobby Plan**) confirmed:

- **`multicloud-decision-engine-api`** (`prj_FquJoloudZceECKX0C2wWpjU87uG`):
  - Current production deployment (`dpl_6JfpvCCzLzufPZvqyaEtTpK3aT17`, `https://multicloud-decision-engine-api.vercel.app`) is `READY` and connected to Supabase Free Plan (`icfg_w9WaHNfPFbCt2tu1RfkjwBGi`, `store_POPFuF8UQhyGAK2C`), returning `HTTP 200` on `/health` (`dialect: "postgresql"`, `connected: true`).
  - **Finding:** That live deployment runs the **pre-Phase-1** codebase (`iad1` region, `maxDirectZipMB: 4.5`, missing `X-Frame-Options` / `X-Content-Type-Options`, `CORS_ORIGINS` containing `http://localhost:5173`, no `APP_ENV`, no `BLOB_READ_WRITE_TOKEN`).
- **`multicloud-decision-engine-web`** (`prj_KLUh98Mc9i2gdUdLGna0Nf87qojF`):
  - Current production deployment (`dpl_9hDi8MkoxehhqrLw8kTH1mktATCB`, `https://multicloud-decision-engine-web.vercel.app`) is `READY` with `VITE_API_BASE_URL=https://multicloud-decision-engine-api.vercel.app` and `VITE_APP_ENV=DEMO / VERCEL` (`Preview` & `Production`), running the **pre-Phase-1** UI.
- **Phase 1.5 Deployment Status:** **BLOCKED (Awaiting User Approval to Push & Publish)** — Per explicit prompt instructions (*"Do not push to GitHub or publish production deployments without explicit user approval"*), the updated code and `backend/vercel.json` (`bom1`) were prepared and verified locally but not published.

---

## 11. Blob Storage Verification Results

- **Status:** **PASS (Mocked Protocol + Local Intake) / BLOCKED (Live Vercel Blob CDN)**
- **Verified via Pytest & Vitest (`test_blob_upload_and_intake.py`, `app.test.tsx`):**
  - Direct small ZIP uploads (`4.0` MiB serverless cap / `50` MB local), server-issued short-lived HMAC client tokens, user/project ownership isolation, SSRF `validate_blob_url_for_upload` defense (`follow_redirects=False`), `finally:` temporary Blob cleanup (even when uploaded ZIPs fail safety checks), duplicate replay rejection (`409`), MIME/extension/size checks, encrypted ZIP/bomb/traversal/symlink rejection, secret redaction, progress bar, abort, retry UI, and truthful `501 BLOB_NOT_CONFIGURED` fallback.
- **Live Store State:** Vercel inspection confirmed `BLOB_READ_WRITE_TOKEN` is currently unset on `multicloud-decision-engine-api`. Live CDN round-trip verification awaits optional user creation/connection of a `private` Vercel Blob store (within Hobby free tier).

---

## 12. Terraform Validation Results

- **Status:** **PASS (HCL2 Formatting + Provider Configuration Validation via HashiCorp Terraform `v1.9.8`)**
- **Executed Locally in Isolated Directories with HashiCorp Terraform `v1.9.8`:**
  - `terraform fmt -check -recursive -diff terraform-templates`: **PASS** across all 4 static patterns (`single-aws-web-api`, `single-azure-web-api`, `single-gcp-web-api`, `hybrid-aws-gcp-web-api`).
  - Dynamic HCL generation (`_render_aws_files`, `_render_azure_files`, `_render_gcp_files`, `_render_hybrid_aws_gcp_files`) + `terraform fmt -check -recursive -diff`: **PASS** (`4/4`).
  - `terraform init -backend=false -no-color && terraform validate -no-color` across all 4 static patterns + all 4 dynamically generated HCL bundles using cached official providers (`hashicorp/aws v5.100.0`, `hashicorp/azurerm v4.15.0` SHA256-verified, `hashicorp/google v6.50.0`): **PASS (`8/8`, `TOTAL_TF_VALIDATE_FAILS=0`, every target printed `Success! The configuration is valid.`)**.
  - Resolved real schema incompatibility uncovered during live validation: updated `google_sql_database_instance.postgres.settings.ip_configuration` in `single-gcp-web-api` from removed `require_ssl = true` to `ssl_mode = "ENCRYPTED_ONLY"` for `hashicorp/google` `~> 6.10`.
  - Note: Neither `terraform plan` nor `terraform apply` was executed; temporary validation directories in `/tmp` were deleted after completion.

---

## 13. GitHub Actions Results

- **Status:** **BLOCKED (Awaiting User Push Approval)**
- `.github/workflows/ci.yml` defines least-privilege (`contents: read`) automated execution across 4 jobs:
  1. `backend` (Python 3.12, Ruff, Pytest + 80% coverage gate, `pip-audit`)
  2. `backend-postgres` (`postgres:16-alpine` service running live `pg8000` & migration tests)
  3. `frontend` (Node 22 LTS, `npm ci`, `tsc`, Vitest, Vite build, `npm audit`)
  4. `security-and-terraform` (Gitleaks `v8.21.2` + `terraform fmt -check` + isolated `terraform init -backend=false && validate` across static & generated templates)
- Verified `gitleaks` (`0` leaks on working tree and git commit history), `terraform fmt -check`, and isolated `terraform init -backend=false && terraform validate` (`8/8`) locally; full GitHub-hosted runner status awaits `git push` approval.

---

## 14. Security Audit Results

- **Password Hashing:** `PBKDF2-HMAC-SHA256`, `600,000` iterations, `16`-byte CSPRNG salt, constant-time verify + dummy hash timing mitigation — **PASS**.
- **Sessions:** `secrets.token_urlsafe(32)`, SHA-256 hash stored in `auth_sessions`, finite TTL (`24h`/`12h`), instant logout revocation — **PASS**.
- **Ownership & Cross-User Isolation:** `403 FORBIDDEN` verified across all project, finding, import, profile, recommendation, graph, upload, and Terraform artifact routes — **PASS**.
- **Shared Rate Limiting:** DB-backed atomic `rate_limit_counters` verified across simulated separate app instances + concurrency — **PASS**.
- **CORS & Security Headers:** Production `CORS_ORIGINS` fails closed against `*` and plain HTTP; `nosniff`, `DENY`, `strict-origin-when-cross-origin`, `no-store` verified — **PASS**.
- **Input / Archive / SSRF / Redaction:** Zero code execution, ZIP bomb/traversal/symlink/encrypted rejection, secret redaction, canonical Blob SSRF URL verification — **PASS**.
- **Secret Scan (`gitleaks v8.21.2`):** Clean (`no leaks found`) — **PASS**.

---

## 15. Performance Measurements

Observed locally against live `uvicorn` (`127.0.0.1:18766`, warm SQLite) and production Vite build (`dist/`):

| Metric | Measured Result |
|---|---|
| Frontend entry JS bundle (`index-*.js`) | **`155.69 kB`** (`43.88 kB` gzip) — reduced 46.7% from Phase 1 (`291.99 kB`) via lazy routes/3D |
| `GET /health` | `1.54 ms` |
| `GET /v1/catalogue` | `2.82 ms` |
| `POST /v1/auth/demo` | `4.14 ms` |
| `POST /v1/demo/load` | `7.16 ms` |
| `PUT /v1/projects/{id}/requirement-profiles` | `3.95 ms` |
| `POST /v1/projects/{id}/recommendations` | `11.08 ms` |
| `GET /v1/projects/{id}` (batched queries) | `5.76 ms` |
| `GET /v1/architectures/{id}/graph` | `2.84 ms` |
| `POST /v1/architectures/{id}/terraform` | `3.94 ms` |
| `GET /v1/artifacts/{id}/download` | `2.12 ms` |
| Full Playwright Desktop + Mobile E2E Suite | `12.03 s` (including preview build `3.95 s`) |

*(Measurements reflect local host execution with SQLite; live Vercel Mumbai `bom1` + Mumbai Supabase/Neon round-trip latency depends on external network/cold start and should be measured via `docs/PRODUCTION_VERIFICATION.md` post-deploy.)*

---

## 16. Free-Tier Compatibility (₹0 Budget)

- **Vercel Hobby (`$0/month`):** Verified account on Hobby plan; `backend/vercel.json` specifies single region `bom1` (Mumbai, Hobby-supported); payload kept `<= 4.0 MiB` direct under Vercel's `4.5 MB` hard cap; no paid compute add-ons used.
- **PostgreSQL (`$0/month`):** Existing linked Supabase Free Plan (`500 MB`, `5 GB` transfer, pauses after 7 idle days) OR Neon Free Tier in `ap-south-1` (`1 GB`, `100 CU-hrs/mo`, scales to zero cleanly in 5 min without 7-day lock).
- **Vercel Blob (`$0/month` optional):** Hobby tier includes `1 GB` storage, `10 GB` egress, `10,000` simple ops, and `2,000` advanced ops/mo (never auto-billed; throttles on exhaustion); app remains fully functional for `<= 4.0 MiB` ZIPs, GitHub import, and Sample Project without Blob.
- **GitHub Actions & Dependabot (`$0/month`):** Free unlimited runner minutes on public repository (`ubuntu-latest`).

---

## 17. Required Manual User Actions (Single Checklist)

Complete these steps in order after reviewing the local changes:

1. **Commit & Push to GitHub (User Approval Required):**
   - Stage and commit Phase 1 + Phase 1.5 files on `main` (`git status` to review) and `git push origin main`.
2. **Verify GitHub Actions CI Run:**
   - Confirm `backend`, `backend-postgres`, `frontend`, and `security-and-terraform` jobs pass on `github.com/prathamforgelab/Multi-Cloud-Decision-Engine/actions`.
3. **Update Backend Vercel Environment & Region (`multicloud-decision-engine-api`):**
   - Set `APP_ENV=production` (`Production`) and remove `http://localhost:5173` from `CORS_ORIGINS` (`Production` -> keep `https://multicloud-decision-engine-web.vercel.app`).
   - Confirm Supabase database (`ap-south-1` Mumbai preferred) is unpaused and active (or switch `DATABASE_URL` to Neon `ap-south-1` pooled URL).
   - *(Optional for >4.0 MiB ZIP uploads)*: In Vercel Storage, create a **Private** Vercel Blob store, connect it to `multicloud-decision-engine-api` (`BLOB_READ_WRITE_TOKEN`), and set `BLOB_ACCESS_MODE=private`.
4. **Publish Deployments on Vercel:**
   - Trigger/approve Vercel production deployments for `multicloud-decision-engine-api` (verifying `bom1` region) and `multicloud-decision-engine-web`.
5. **Execute Production Verification Checklist:**
   - Follow [docs/PRODUCTION_VERIFICATION.md](docs/PRODUCTION_VERIFICATION.md) against `https://multicloud-decision-engine-api.vercel.app` and `https://multicloud-decision-engine-web.vercel.app` and verify `x-vercel-id: bom1::...`, PostgreSQL persistence, user isolation, and optional Blob upload cleanup.

---

## 18. Remaining Limitations

- Live PostgreSQL (`backend-postgres` CI job & Supabase/Neon), live Vercel Phase 1.5 production deployment (`bom1`), and live GitHub Actions execution remain externally unverified until push/publish approval is granted.
- Synthetic pricing fixtures (effective `2026-01-15`), proposed weights (`30/25/15/15/10/5`), and six-role catalogue scope remain illustrative decision-support approximations rather than provider billing quotes or empirical benchmarks.

---

## 19. Final Production Readiness Assessment

### Acceptance Criteria Classification Matrix (Section 14)

| # | Requirement | Status | Supporting Evidence |
|---|---|---|---|
| 1 | Backend linting | **PASS** | `.venv/bin/ruff check .` returned `All checks passed!` (`0` errors). |
| 2 | Backend tests | **PASS** | `pytest` passed `32` tests (`test_auth_and_isolation`, `test_blob_upload_and_intake`, `test_engine*`, `test_graph_terraform_and_lifecycle`, `test_intake_and_analyzer`, plus 3 SQLite/rate-limit/concurrency tests); `1` test (`test_live_postgresql_pg8000_lifecycle_and_migrations`) skipped cleanly because `TEST_POSTGRES_URL` is unset locally. |
| 3 | Application coverage verification | **PASS** | `pytest --cov=app --cov-fail-under=80` measured **`87.83%`** across `2,678` statements (`326` missed). |
| 4 | Frontend tests | **PASS** | `npm test` (Vitest) passed `12 passed (12)` in `src/test/app.test.tsx`. |
| 5 | TypeScript validation | **PASS** | `npx tsc -b --noEmit` completed with `0` errors. |
| 6 | Production build | **PASS** | `npm run build` succeeded (`2,166` modules; entry chunk reduced to `155.69 kB` / `43.88 kB` gzip). |
| 7 | Dependency audits | **PASS** | `pip-audit -r requirements.txt` (`No known vulnerabilities found`, exit `0`) and `npm audit --audit-level=high` (`found 0 vulnerabilities`, exit `0`) passed cleanly. |
| 8 | Secret scanning | **PASS** | Gitleaks `v8.21.2` (`--no-git` working tree and git commit history) reported `no leaks found`. |
| 9 | Live PostgreSQL integration | **BLOCKED** | `pg8000` compiled DDL for all `22` ORM tables and normalized Supabase/SSL URLs cleanly, and live pre-Phase-1 `/health` reported `postgresql` connected, but no local Postgres daemon/`docker` is installed and live Phase 1.5 tests await push to CI (`postgres:16-alpine`) or user-approved deployment. |
| 10 | Database migration verification | **PASS** | Automated SQLite migration test verified legacy pre-Phase-1 `users` column upgrade, `ix_projects_user_id` creation, `rate_limit_counters` table/pruning, and `22`-table PostgreSQL DDL compilation (live Postgres migration run covered by item 9). |
| 11 | Live Vercel backend deployment | **BLOCKED** | Pre-Phase-1 deployment `dpl_6JfpvCCzLzufPZvqyaEtTpK3aT17` inspected read-only; Phase 1.5 Mumbai (`bom1`) publish awaits explicit user push/publish approval. |
| 12 | Live Vercel frontend deployment | **BLOCKED** | Pre-Phase-1 deployment `dpl_9hDi8MkoxehhqrLw8kTH1mktATCB` inspected read-only; Phase 1.5 Vite build publish awaits explicit user push/publish approval. |
| 13 | Production authentication | **BLOCKED** | Registration, `PBKDF2` hashing, session expiry/revocation, logout, and isolated demo sessions passed locally & in Playwright E2E; live Vercel verification awaits deployment publish. |
| 14 | Production user isolation | **BLOCKED** | Cross-user `403 FORBIDDEN` ownership checks across all project, finding, profile, architecture, upload, and artifact routes plus multi-instance DB rate-limiting passed locally; live verification awaits deployment publish. |
| 15 | Live Blob upload, if configured | **NOT APPLICABLE** | `BLOB_READ_WRITE_TOKEN` is currently unset on `multicloud-decision-engine-api`; signed direct-to-Blob upload protocol, SSRF checks, ZIP bomb/traversal/symlink guards, `finally:` cleanup, and `501` fallback passed locally in pytest/Vitest. Becomes applicable if user connects an optional Vercel Blob store. |
| 16 | GitHub Actions execution | **BLOCKED** | `.github/workflows/ci.yml` configured and validated locally for Ruff/pytest/coverage/Vite/Gitleaks/`terraform fmt`; remote execution awaits explicit user `git push` approval. |
| 17 | Terraform configuration validation | **PASS** | HashiCorp Terraform `v1.9.8` `terraform fmt -check -recursive` and isolated `terraform init -backend=false && terraform validate` passed **`8/8`** (`4` static patterns + `4` generated HCL bundles with `aws v5.100.0`, `azurerm v4.15.0`, `google v6.50.0`), zero `plan`/`apply`, after fixing `require_ssl` -> `ssl_mode = "ENCRYPTED_ONLY"` for GCP v6. |
| 18 | End-to-end workflow verification | **PASS** | Live Playwright Chromium E2E (`scripts/e2e_playwright.py`) verified full desktop user journey (`12.03s`, `0` console errors, `0` unexpected HTTP 4xx/5xx, real `.zip` download). Live deployed E2E awaits publish. |
| 19 | Mobile responsiveness | **PASS** | Playwright mobile viewport (`390x844`) verified drawer toggle navigation, public/auth pages, and `<= 4px` horizontal overflow. |
| 20 | Documentation verification | **PASS** | Updated `README.md`, `backend/README.md`, `.env.example`, `docs/{ARCHITECTURE,API_AND_SECURITY,DATABASE_SCHEMA,EVALUATION_PLAN}` and added `docs/{DEPLOYMENT_GUIDE,PRODUCTION_VERIFICATION,TROUBLESHOOTING}` and `PHASE_1_FINAL_VERIFICATION_REPORT.md`. |

- **Code, Local Correctness, Security, Terraform & Client Bundle Readiness:** **READY FOR DEPLOYMENT** (all local code, schema, Terraform `8/8`, security, E2E, mobile, lint, coverage, and build gates passed).
- **Live Production Verification Gate:** **CONDITIONALLY BLOCKED** solely on user approval to push to GitHub and publish to Vercel (and external Postgres access in CI). Per Section 14, **Phase 1.5 local code & verification readiness is complete, while live external requirements (`#9`, `#11–#14`, `#16`) remain `BLOCKED` until Section 17 manual steps execute (`#15` Live Blob upload is `NOT APPLICABLE` unless connected).**

---

## 20. Phase 2 GO / NO-GO Decision

**Decision: CONDITIONAL NO-GO for Phase 2 until Manual Deployment Checklist (Section 17) passes in Live Production & CI.**

Rationale: Every architectural, security, correctness, multi-instance DB rate-limiting, code-splitting, Terraform `8/8` (`fmt` + `validate`), E2E, and documentation requirement under our control is implemented and verified cleanly locally. However, Section 14 explicitly gates Phase 1 final sign-off on actual GitHub Actions execution (including live `postgres:16`) and live Vercel backend/frontend verification. Once the user completes Steps 1–5 of Section 17 cleanly and confirms green CI + live smoke checks, **Phase 2 is an immediate GO**.
