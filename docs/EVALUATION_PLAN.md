# Proposed Evaluation Plan (Non-Measured Project Targets)

This document defines the evaluation protocol proposed for the B.Tech major project (**28_CSAI_4A_14**). These items are evaluation objectives and test targets, **not** claimed empirical measurements.

| Evaluation Area | Proposed Verification Criterion | Status in Demo Build |
|---|---|---|
| **Import & Static Analysis Safety** | Zero code execution; path traversal and nested archive rejection; secret redaction on synthetic credentials | Verified via automated Pytest suite on synthetic fixtures |
| **Hard-Constraint Fidelity** | Disallowed providers, >2 providers, unsupported residency, hard availability gaps, and `unknown` security flags must exclude candidates with explicit reason codes | Verified via automated Pytest suite |
| **Scoring Reproducibility** | Identical confirmed inputs + weights reproduce exact scores; `totalScore` equals sum of displayed dimension contributions | Verified via automated Pytest suite |
| **2D / 3D Graph Synchronization** | Same JSON graph drives 2D React Flow, 3D Three.js, and accessible node/edge index; selection syncs by stable ID | Verified via Vitest component tests and manual review |
| **IaC Allowlist & Review Guard** | Only allowlisted patterns render HCL; invalid slugs rejected; `plan`/`apply` disabled; CLI absence reported honestly | Verified via automated Pytest and Vitest suites |
| **Faculty Demo Walkthrough** | End-to-end sample flow from intake through Terraform download on named local hardware and deployed Vercel URLs | Ready for live demonstration; Vercel deployment check pending user account connection |
