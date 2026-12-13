# Production Verification Runbook

Run this verification checklist immediately after pushing Phase 1/1.5 changes to GitHub and publishing the backend (`multicloud-decision-engine-api`) and frontend (`multicloud-decision-engine-web`) deployments on Vercel.

---

## 1. Backend Health, Headers & Capabilities (`multicloud-decision-engine-api`)

Replace `<API_URL>` with `https://multicloud-decision-engine-api.vercel.app`.

```bash
# 1. Verify HTTP 200, PostgreSQL connectivity, Mumbai region header (bom1), and Phase 1.5 fields
curl -i -sS "<API_URL>/health"

# Expected JSON checks:
# - "status": "ok"
# - "serverless": true
# - "database": {"configured": true, "connected": true, "dialect": "postgresql", "durable": true}
# - "capabilities": {"maxDirectZipUploadMB": 4.0, ...}
# Expected headers:
# - x-content-type-options: nosniff
# - x-frame-options: DENY
# - x-vercel-id: bom1::... (once deployed with backend/vercel.json)

# 2. Verify upload capabilities
curl -sS "<API_URL>/v1/uploads/capabilities"

# 3. Verify OpenAPI & Swagger UI
curl -I -sS "<API_URL>/docs"
curl -I -sS "<API_URL>/openapi.json"
```

---

## 2. Production Authentication, Isolation & Rate Limiting Smoke Test

```bash
# 1. Confirm protected routes reject unauthenticated access (401 AUTHENTICATION_REQUIRED)
curl -i -sS "<API_URL>/v1/projects"

# 2. Confirm production CORS rejects unauthorized / plain HTTP origins (no Access-Control-Allow-Origin for evil.example)
curl -i -sS -X OPTIONS "<API_URL>/v1/projects" \
  -H "Origin: http://localhost:5173" \
  -H "Access-Control-Request-Method: GET"

# 3. Create isolated demo session A & demo project A
DEMO_A=$(curl -sS -X POST "<API_URL>/v1/auth/demo")
TOK_A=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["accessToken"])' <<< "$DEMO_A")
PROJ_A=$(curl -sS -X POST "<API_URL>/v1/demo/load" -H "Authorization: Bearer $TOK_A")
PID_A=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["projectId"])' <<< "$PROJ_A")

# 4. Create isolated demo session B and verify cross-user access returns HTTP 403 FORBIDDEN
DEMO_B=$(curl -sS -X POST "<API_URL>/v1/auth/demo")
TOK_B=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["accessToken"])' <<< "$DEMO_B")
curl -i -sS -H "Authorization: Bearer $TOK_B" "<API_URL>/v1/projects/$PID_A"

# 5. Clean up demo sessions/projects (delete project & logout)
curl -sS -X DELETE -H "Authorization: Bearer $TOK_A" "<API_URL>/v1/projects/$PID_A"
curl -sS -X POST -H "Authorization: Bearer $TOK_A" "<API_URL>/v1/auth/logout"
curl -sS -X POST -H "Authorization: Bearer $TOK_B" "<API_URL>/v1/auth/logout"
```

---

## 3. Frontend UI & End-to-End Flow (`https://multicloud-decision-engine-web.vercel.app`)

1. Open `/` and confirm zero console errors and zero broken asset requests.
2. Refresh directly on `/catalogue` and `/about` to confirm Vercel SPA fallback rewrite returns HTTP `200`.
3. Navigate directly to `/projects` unauthenticated and confirm Auth Gate renders cleanly.
4. Click **Start Isolated Demo Session** (or **Load Demo Project**) -> verify `/projects/<demo-id>/intake` opens cleanly.
5. Verify **ZIP Upload** (`<= 4.0 MiB` synthetic archive direct, and `> 4.0 MiB` synthetic archive via Vercel Blob if `BLOB_READ_WRITE_TOKEN` is enabled — verifying progress bar, completion, and non-public CDN status).
6. Proceed through **Static Analysis** -> **Requirements** (confirm profile) -> **Recommendations** (verify hard constraint explanations + weight recalculate) -> **Compare** -> **2D / 3D Architecture Studio** -> **Terraform Lab** (**Generate & Validate** + **Download ZIP Bundle**).
7. Click the header account menu and click **Sign Out** -> refresh page and confirm protected routes prompt authentication again.
8. Verify mobile layout (`390x844` responsive drawer) shows no horizontal overflow.
