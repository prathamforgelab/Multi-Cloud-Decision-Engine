# Troubleshooting Guide

## 1. Backend Returns `503 DATABASE_NOT_CONFIGURED` on Vercel
- **Cause:** `VERCEL=1` is set and none of `DATABASE_URL`, `DATABASE_POSTGRES_URL`, `POSTGRES_URL`, or Prisma/non-pooling equivalents are configured. Production intentionally refuses silent SQLite `/tmp` fallback to prevent data loss.
- **Fix:** Attach Neon or Supabase PostgreSQL in Vercel project Settings -> Environment Variables (`Production` and `Preview`), then trigger a redeploy.

## 2. Backend Crashes or Rejects `pg8000` Query Arguments (`sslmode` / `pgbouncer`)
- **Cause:** Standard libpq parameters such as `?sslmode=require&pgbouncer=true&supa=base-pooler.x` cause `TypeError` if passed directly to `pg8000.dbapi.connect()`.
- **Fix:** `backend/app/db/base.py` (`_normalize_db_url_and_args`) strips unsupported libpq query args and builds a Python `ssl.SSLContext` automatically. If using custom CA certificates, set `sslmode=verify-full`; otherwise `sslmode=require` works out of the box.

## 3. Supabase Free-Tier Connection Refused After Inactivity
- **Cause:** Supabase pauses free projects after 7 consecutive days of zero database traffic.
- **Fix:** Open the Supabase Dashboard, click **Restore / Resume project**, wait ~1 minute, and call `GET /health` again. Alternatively migrate `DATABASE_URL` to **Neon Free Tier (`ap-south-1`)**, which scales compute to zero after 5 minutes and auto-wakes automatically on the next request.

## 4. Browser Blocked by CORS in Production
- **Cause:** `CORS_ORIGINS` is missing the exact HTTPS frontend domain, uses HTTP instead of HTTPS, or contains only `*` (which `Settings.cors_origin_list` strips in production for fail-closed security).
- **Fix:** Set `CORS_ORIGINS=https://multicloud-decision-engine-web.vercel.app` (comma-separated without trailing slashes) on the backend project and redeploy.

## 5. Large ZIP Upload Fails with `413` or `501 BLOB_NOT_CONFIGURED`
- **Cause:** Vercel Functions reject HTTP request bodies exceeding `4.5 MB`. The backend caps direct multipart uploads on serverless at `4.0 MiB` (`MAX_ZIP_MB_SERVERLESS=4.0`) to preserve multipart overhead headroom.
- **Fix:**
  - Keep archives under `4.0 MiB` for direct upload without Blob, use read-only GitHub repository import, or use the bundled Sample Project; **or**
  - Create a **Private Vercel Blob store**, connect `BLOB_READ_WRITE_TOKEN` to `multicloud-decision-engine-api`, and ensure `BLOB_ACCESS_MODE=private` matches the store configuration.

## 6. Vercel Blob Ingest Returns `502 BLOB_ACCESS_DENIED` or `400 INVALID_BLOB_URL`
- **Cause:** `BLOB_ACCESS_MODE` (`private` vs `public`) does not match how the store was created in Vercel Storage, or the token belongs to a different store.
- **Fix:** Verify the store's access mode in Vercel Storage matches `BLOB_ACCESS_MODE` (`private` recommended) and confirm the backend project uses the `BLOB_READ_WRITE_TOKEN` belonging to that same store.

## 7. `401 SESSION_EXPIRED` or `401 SESSION_REVOKED`
- **Cause:** Session TTL (`SESSION_TTL_HOURS=24`, `DEMO_SESSION_TTL_HOURS=12`) elapsed, or the user clicked Sign Out.
- **Fix:** Sign in again or start a fresh isolated demo session (`POST /v1/auth/demo`). Expired sessions are periodically cleaned from `auth_sessions` by `cleanup_expired_records`.

## 8. `429 RATE_LIMIT_EXCEEDED`
- **Cause:** Client IP or authenticated user exceeded `AUTH_RATE_LIMIT_PER_MINUTE` (`20`), `DEMO_RATE_LIMIT_PER_MINUTE` (`15`), or `WRITE_RATE_LIMIT_PER_MINUTE` (`60`).
- **Fix:** Respect the `Retry-After` response header before retrying. Behind Vercel, counters are shared atomically via the `rate_limit_counters` table in PostgreSQL across all serverless instances.

## 9. Terraform Lab Shows `"Static template checks only — Terraform CLI validation not run."`
- **Cause:** The `terraform` binary is not bundled in Vercel Python serverless images (`shutil.which("terraform")` returns `None`).
- **Fix:** This is expected behavior in serverless mode. Full `terraform fmt -check` and isolated `terraform init -backend=false && terraform validate` execute in GitHub Actions (`.github/workflows/ci.yml`) or locally when Terraform CLI >= 1.6 is installed.
