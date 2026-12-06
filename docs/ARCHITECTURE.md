# Architecture & Module Design

## Module Boundaries

1. **Intake Gateway (`backend/app/services/intake.py`):**
   - Validates sample repository, read-only GitHub repositories (`https://github.com/<owner>/<repo>`), and uploaded `.zip` archives.
   - Enforces path traversal rejection (`..`, absolute paths, Windows drive prefixes), ignores symlinks and special files, refuses nested archive expansion, limits inspected text files to 1 MB, and caps expanded bytes at 200 MB.
   - On Vercel serverless, respects the 4.5 MB direct request-body cap and exposes `/v1/uploads/capabilities` to disclose whether direct Blob upload is configured.

2. **Static Analyzer (`backend/app/services/analyzer.py`):**
   - Executes deterministic regex rules over allowlisted manifest/source text without running user scripts or package managers.
   - Redacts connection strings, AWS access keys, GitHub tokens, Bearer JWTs, PEM private keys, and `SECRET`/`PASSWORD` assignments before persisting `evidence_excerpt_sanitized`.

3. **Requirement Manager (`backend/app/services/requirements.py`):**
   - Stores immutable sequential versions of `RequirementProfile` along with per-field provenance (`inferred`, `user-entered`, `demo-fixture`).
   - Enforces an explicit confirmation gate (`is_confirmed == True`) before recommendation execution.

4. **Catalogue, Constraint Filter, Estimator & Scorer (`backend/app/services/catalogue.py`, `backend/app/services/engine.py`):**
   - Evaluates single-cloud candidates (`aws`, `azure`, `gcp`) first, then pairwise hybrids (`maxProviders <= 2`, never 3-provider topologies).
   - Executes hard feasibility predicates prior to weighted scoring; `"unknown"` attributes (such as unverified cross-cloud secret federation) trigger `UNKNOWN_REQUIRES_REVIEW` rather than silently passing.
   - Normalizes editable weights proportionally (`weight / sum_weights`), computes `weightedContribution = round(normalizedScore * normalizedWeight, 2)`, and derives `totalScore` directly as the sum of displayed contributions so every ranking is mathematically reproducible on screen.

5. **Shared Graph Serializer (`backend/app/services/graph.py`):**
   - Emits stable role-anchored node IDs (`node_ingress`, `node_api`, `node_db`, `node_storage`, `node_identity`, `node_observability`) and explicit `crossesProviderBoundary` flags consumed identically by React Flow (2D), Three.js (3D), and the keyboard-accessible node/edge index.

6. **Terraform Lab & Validation Worker (`backend/app/services/terraform.py`):**
   - Maps only allowlisted patterns (`single-aws-web-api`, `single-azure-web-api`, `single-gcp-web-api`, `hybrid-aws-gcp-web-api`) with regex-validated identifiers (`^[a-z][a-z0-9-]{2,32}$`) and allowlisted region codes.
   - Never runs `terraform plan` or `terraform apply` and never accepts cloud credentials.
