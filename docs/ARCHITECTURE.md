# Architecture & Module Design

## Module Boundaries

1. **Authentication, Session & Ownership Layer (`backend/app/core/security.py`, `backend/app/services/auth.py`, `backend/app/routers/auth.py`, `backend/app/core/rate_limit.py`):**
   - Implements user registration and sign-in with PBKDF2-HMAC-SHA256 (`600,000` iterations, 16-byte CSPRNG salt, constant-time `hmac.compare_digest` + dummy hash timing mitigation) and DB-backed CSPRNG opaque bearer tokens stored as SHA-256 hashes in `auth_sessions`.
   - Enforces session expiration (`SESSION_TTL_HOURS` / `DEMO_SESSION_TTL_HOURS`), immediate revocation on `POST /v1/auth/logout`, and per-user ownership checks (`get_owned_project_or_raise`, `get_owned_architecture_or_raise`, `get_owned_artifact_or_raise`) on every workspace route.
   - Provides `POST /v1/auth/demo` so each visitor receives an isolated demo user (`usr_demo_*`) and demo project (`demo-*`) instead of mutating a globally shared demo workspace.
   - Adds **database-backed shared rate limiting** (`backend/app/core/rate_limit.py` via `RateLimitCounter` atomic upserts across PostgreSQL/SQLite so counters persist across serverless instances), fail-closed production CORS validation (rejecting `*` and non-HTTPS origins when `APP_ENV=production` or `VERCEL_ENV=production`), and response security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Cache-Control: no-store`).

2. **Database Lifecycle & Additive Migrations (`backend/app/db/base.py`, `backend/app/db/migrations.py`, `backend/app/db/models.py`):**
   - Preserves compatibility with local SQLite and deployed PostgreSQL (`pg8000` + `NullPool` + TLS SSL context normalization).
   - Runs idempotent additive schema upgrades (`_apply_additive_migrations`) without destructive drops/resets, adds relational foreign-key indexes (`ix_projects_user_id`), cleans expired sessions/uploads/rate-limit windows/demo users safely, batches architecture/project serialization queries (`serialize_architectures`, `list_project_summaries`), and sanitizes credentials from DB initialization logs.

3. **Intake Gateway & Official Vercel Blob Protocol (`backend/app/services/intake.py`, `backend/app/services/blob_storage.py`, `backend/app/routers/uploads.py`):**
   - Validates sample repository, read-only GitHub repositories (`https://github.com/<owner>/<repo>` with strict branch regex + URL encoding + `follow_redirects=False` streaming reads), direct `.zip` uploads (`50` MB local / `4.0` MiB serverless multipart headroom under Vercel's 4.5 MB cap), and larger `.zip` uploads (up to `50` MB) via official `@vercel/blob/client` protocol.
   - Server issues short-lived, HMAC-signed, pathname-pinned Blob client tokens (`vercel_blob_client_<storeId>_...`), tracks `PendingBlobUpload` state, enforces SSRF URL pinning to the store's canonical `blob.vercel-storage.com` host (`follow_redirects=False`), validates ZIP traversal, declared uncompressed size bombs, encrypted archives, control bytes, symlinks, and nested archives, and deletes the temporary Blob inside `finally:`.

4. **Static Analyzer (`backend/app/services/analyzer.py`):**
   - Executes deterministic pattern rules over allowlisted manifest/source text without running user scripts or package managers.
   - Redacts connection strings, AWS access keys, GitHub tokens, Bearer JWTs, PEM private keys, and `SECRET`/`PASSWORD` assignments before persisting `evidence_excerpt_sanitized`.

5. **Requirement Manager (`backend/app/services/requirements.py`):**
   - Stores immutable sequential versions of `RequirementProfile` along with per-field provenance (`inferred`, `user-entered`, `demo-fixture`), validates stored JSON payloads cleanly, and enforces an explicit confirmation gate (`is_confirmed == True`) before recommendation execution.

6. **Catalogue, Constraint Filter, Estimator & Scorer (`backend/app/services/catalogue.py`, `backend/app/services/engine.py`):**
   - Evaluates single-cloud candidates (`aws`, `azure`, `gcp`) first, then pairwise hybrids (`maxProviders <= 2`), resolving per-service regional support (`attributes_json["regions"]`) and catalogue integrity safely.
   - Applies hard feasibility predicates prior to weighted scoring:
     - Hard budget rejects BOTH cost exceedance (`BUDGET_EXCEEDED`) and incomplete/unknown cost estimates (`BUDGET_ESTIMATE_INCOMPLETE`).
     - Security checks explicitly validate `encryption-at-rest`, `encryption-in-transit`, `managed-identity-or-secrets`, and reject unknown/unsupported custom security capabilities (`SECURITY_CAPABILITY_UNSUPPORTED`, `UNKNOWN_REQUIRES_REVIEW`).
     - Hard availability distinguishes individual component SLAs from serial composite architecture availability (`CRITICAL_AVAILABILITY_ROLES` + hybrid transit factor) and rejects missing/invalid SLA metadata (`AVAILABILITY_UNKNOWN`, `AVAILABILITY_UNSUPPORTED`).
   - Normalizes editable weights proportionally (`weight / sum_weights`), computes `weightedContribution = round(normalizedScore * normalizedWeight, 2)` equal to `totalScore`, and generates directionally consistent hybrid-margin ranking explanations.

7. **Shared Graph Serializer & Terraform Lab (`backend/app/services/graph.py`, `backend/app/services/terraform.py`):**
   - Emits deterministic sorted role-anchored node IDs and edges with `crossesProviderBoundary` flags shared across React Flow (2D), Three.js (3D), and the keyboard-accessible node/edge index.
   - Maps allowlisted patterns (`single-aws-web-api`, `single-azure-web-api`, `single-gcp-web-api`, `hybrid-aws-gcp-web-api`) with strict regex slug validation, never runs `terraform plan` or `apply`, and downloads review-only ZIP bundles via authenticated `Authorization: Bearer` fetch requests.
