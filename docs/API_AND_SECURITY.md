# API & Security Reference (Phase 1)

This document summarizes all HTTP API routes, authentication rules, security controls, and deployment requirements implemented in Phase 1.

## Authentication Model

All workspace API endpoints require an `Authorization: Bearer <token>` header backed by `auth_sessions` in the database (`SHA-256(token)` lookup). Tokens are generated with `secrets.token_urlsafe(32)`, expire automatically (`SESSION_TTL_HOURS` for registered accounts, `DEMO_SESSION_TTL_HOURS` for demo sessions), and can be revoked immediately via `POST /v1/auth/logout`.

| Endpoint | Auth Required | Purpose |
|---|---|---|
| `GET /health` | No | Service health, DB dialect/connectivity status, upload & CLI capability flags (no secrets exposed) |
| `GET /v1/catalogue` | No | Curated service catalogue across AWS, Azure, GCP with fixture pricing notes |
| `GET /v1/uploads/capabilities` | No | Direct ZIP upload caps (`4.0` MiB serverless / `50` MB local), expanded limits, and `directBlobUploadEnabled` flag |
| `POST /v1/auth/register` | No (rate limited) | Register account (PBKDF2-HMAC-SHA256, 600k iterations) and issue session token |
| `POST /v1/auth/login` | No (rate limited) | Authenticate credentials with constant-time timing mitigation |
| `POST /v1/auth/demo` | No (rate limited) | Provision isolated `usr_demo_*` guest account + token |
| `GET /v1/auth/me` | Yes | Return current user metadata, `sessionKind`, and `expiresAt` |
| `POST /v1/auth/logout` | Yes | Immediately revoke active bearer session (`204`) |
| `POST /v1/demo/load` | Yes | Create/reset a seeded Sample Project isolated to the caller's `user_id` |
| `GET /v1/projects` / `POST /v1/projects` | Yes | List caller's own projects / create a project owned by caller |
| `GET` / `DELETE /v1/projects/{id}` | Yes (Owner) | Read or cascade-delete caller's project (`403` for non-owners) |
| `POST /v1/projects/{id}/imports/github` | Yes (Owner) | Sample or bounded read-only public GitHub repo inspection |
| `POST /v1/projects/{id}/imports/zip` | Yes (Owner) | Direct multipart `.zip` upload and bounded static inspection |
| `POST /v1/projects/{id}/uploads/blob-init` | Yes (Owner) | Authorize scoped `mcde-uploads/<uid>/<pid>/<upl>/file.zip` Blob upload (`501` if Blob unconfigured) |
| `POST /v1/projects/{id}/uploads/blob-token` | Yes (Owner) | Exchange server-authorized `uploadId` for HMAC-SHA256 `@vercel/blob/client` short-lived token |
| `POST /v1/projects/{id}/uploads/blob-ingest` | Yes (Owner) | SSRF-verified Blob fetch (`follow_redirects=False`), ZIP safety inspection, and `finally:` Blob deletion |
| `PATCH /v1/projects/{id}/findings/{fid}` | Yes (Owner) | Confirm/edit/dismiss static analysis finding |
| `PUT /v1/projects/{id}/requirement-profiles` | Yes (Owner) | Create immutable versioned profile (`confirm=true` unlocks recommendations) |
| `POST /v1/projects/{id}/recommendations` | Yes (Owner) | Evaluate hard constraints, normalize weights, rank single-cloud & pairwise hybrids |
| `GET /v1/projects/{id}/architectures` | Yes (Owner) | List evaluated feasible & excluded candidates for latest profile |
| `GET /v1/architectures/{id}/graph` | Yes (Owner) | Shared deterministic 2D/3D/accessible topology JSON |
| `POST /v1/architectures/{id}/terraform` | Yes (Owner) | Render allowlisted HCL bundle & run static/CLI-fmt validation checks |
| `GET /v1/artifacts/{id}/validation-report` | Yes (Owner) | Read structured Terraform validation report |
| `GET /v1/artifacts/{id}/download` | Yes (Owner) | Stream review-only Terraform ZIP bundle (authenticated `fetch` on frontend) |

## Security Controls Summary

1. **No Code Execution & No Cloud Credentials:** Imported repositories and `.zip` archives are parsed purely as text in memory; Terraform templates only accept allowlisted slugs/regions and never run `plan` or `apply`.
2. **ZIP Defense-in-Depth:** Enforces compressed caps (`4.0` MiB serverless direct / `50` MB local or Blob), expanded total size caps (`200` MB) plus pre-decompression central-directory bomb rejection, encrypted entry rejection, control-byte/traversal/absolute-path rejection, symlink/FIFO skipping, nested archive ignoring, and `1 MB` per-file cap.
3. **SSRF & Secret Protection:** Blob ingestion restricts fetches strictly to `https://<storeId>.<BLOB_ACCESS_MODE>.blob.vercel-storage.com/<authorized_pathname>` with `follow_redirects=False`. GitHub reads allow only `https://github.com/<owner>/<repo>` and sanitized branch names. Log messages and DB initialization errors pass through `sanitize_log_text`, and static findings pass through `redact_secrets`.
4. **Shared Rate Limiting & Transport Hardening:** Auth, demo, write, and Blob upload routes enforce atomic **database-backed rate limits** via `rate_limit_counters` (`Retry-After` on `429`) so counters hold across Vercel serverless instances. Backend sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Cache-Control: no-store`. `frontend/vercel.json` applies static security headers. Production `CORS_ORIGINS` rejects wildcards (`*`) and plain HTTP origins.
