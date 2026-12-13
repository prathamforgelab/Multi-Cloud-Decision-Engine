import { describe, expect, it, vi, beforeEach } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { WorkspaceProvider } from "../context/WorkspaceContext";
import { AppRoutes } from "../App";
import { setStoredAuthToken } from "../lib/api";
import type {
  ArtifactBundle,
  AuthMe,
  AuthSession,
  CatalogueResponse,
  HealthStatus,
  ImportJob,
  ProjectDetail,
  ProjectSummary,
  RecommendationSet,
  UploadCapabilities,
} from "../types/domain";

vi.mock("@vercel/blob/client", () => ({
  upload: vi.fn(async (pathname: string) => ({
    url: `https://TestStore123.private.blob.vercel-storage.com/${pathname}`,
    downloadUrl: `https://TestStore123.private.blob.vercel-storage.com/${pathname}`,
    pathname,
    contentType: "application/zip",
    contentDisposition: 'attachment; filename="app.zip"',
  })),
}));

const MOCK_AUTH_USER = {
  userId: "usr_test_001",
  email: "architect@example.com",
  name: "Test Architect",
  isDemo: false,
};

const MOCK_AUTH_SESSION: AuthSession = {
  accessToken: "mcde_ses_mock_token_12345",
  tokenType: "Bearer",
  expiresAt: "2026-12-14T00:00:00Z",
  sessionKind: "user",
  user: MOCK_AUTH_USER,
};

const MOCK_AUTH_ME: AuthMe = {
  ...MOCK_AUTH_USER,
  sessionKind: "user",
  expiresAt: "2026-12-14T00:00:00Z",
};

const MOCK_UPLOAD_CAPS: UploadCapabilities = {
  isServerless: false,
  vercelPayloadCapMB: 4.5,
  maxDirectZipMB: 50,
  maxSynopsisTargetMB: 50,
  maxExpandedMB: 200,
  maxFiles: 5000,
  maxInspectedFileBytes: 1048576,
  directBlobUploadEnabled: false,
  blobAccessMode: "private",
  message: "Local development accepts ZIP uploads up to 50 MB directly; Blob storage is optional.",
};

const MOCK_HEALTH: HealthStatus = {
  status: "ok",
  service: "Multi-Cloud Decision Engine API",
  title: "Multi-Cloud Decision Engine: An Explainable Cloud Architecture Recommendation and Optimization Platform",
  version: "0.1.0",
  environment: "development",
  serverless: false,
  database: {
    configured: true,
    connected: true,
    dialect: "sqlite",
    durable: false,
    note: "Local SQLite active",
  },
  capabilities: {
    terraformCliAvailable: false,
    terraformValidationMode: "static_only",
    directBlobUploadConfigured: false,
    maxDirectZipUploadMB: 50,
    githubTokenConfigured: false,
    cloudDeploymentSupported: false,
  },
  disclaimer: "Decision-support demo. No cloud resources are deployed.",
};

const MOCK_GRAPH = {
  architectureId: "arch_gcp_single",
  architectureName: "GCP Single-Cloud Architecture",
  providers: ["gcp" as const],
  hybrid: false,
  nodes: [
    {
      id: "node_ingress",
      role: "networking-ingress" as const,
      provider: "gcp" as const,
      serviceId: "gcp_net_clb",
      serviceName: "Cloud Load Balancing (HTTPS)",
      label: "TLS Ingress (Cloud Load Balancing)",
      region: "asia-south1",
      position: { x: 90, y: 210, z: 0 },
      attributes: { slaPct: 99.99, capabilityMatch: "confirmed_required", summary: "HTTPS LB", limitations: [] },
    },
    {
      id: "node_api",
      role: "compute" as const,
      provider: "gcp" as const,
      serviceId: "gcp_compute_cloudrun",
      serviceName: "Google Cloud Run",
      label: "API Runtime (Google Cloud Run)",
      region: "asia-south1",
      position: { x: 360, y: 210, z: 0 },
      attributes: { slaPct: 99.95, capabilityMatch: "confirmed_required", summary: "Serverless container", limitations: [] },
    },
    {
      id: "node_db",
      role: "relational-database" as const,
      provider: "gcp" as const,
      serviceId: "gcp_db_cloudsql_postgres",
      serviceName: "Cloud SQL for PostgreSQL",
      label: "Relational DB (Cloud SQL)",
      region: "asia-south1",
      position: { x: 680, y: 90, z: -160 },
      attributes: { slaPct: 99.95, capabilityMatch: "confirmed_required", summary: "Managed Postgres", limitations: [] },
    },
  ],
  edges: [
    {
      id: "edge_ingress_api",
      source: "node_ingress",
      target: "node_api",
      label: "HTTPS / TLS 1.3",
      relationship: "routes_traffic",
      protocol: "HTTPS",
      dataClass: "public API requests",
      crossesProviderBoundary: false,
      egressNote: "Intra-provider traffic within GCP",
    },
    {
      id: "edge_api_db",
      source: "node_api",
      target: "node_db",
      label: "SQL / TLS",
      relationship: "reads_writes",
      protocol: "TCP/5432 (TLS)",
      dataClass: "application relational data",
      crossesProviderBoundary: false,
      egressNote: "Intra-provider traffic within GCP",
    },
  ],
};

const MOCK_REC: RecommendationSet = {
  projectId: "demo-project-001",
  profileId: "prof_001",
  profileVersion: 2,
  feasibleCount: 1,
  excludedCount: 1,
  bestCandidateId: "arch_gcp_single",
  rankingChanged: true,
  rankingSummary: "GCP Single-Cloud Architecture ranked #1 (80.52/100)",
  disclaimer: "Decision-support output, not production-readiness certification.",
  weightsUsed: {
    cost: 30,
    capabilityFit: 25,
    reliability: 15,
    securityAlignment: 15,
    regionalPerformanceFit: 10,
    operationalSimplicity: 5,
  },
  feasibleCandidates: [
    {
      architectureId: "arch_gcp_single",
      projectId: "demo-project-001",
      profileId: "prof_001",
      profileVersion: 2,
      name: "GCP Single-Cloud Architecture",
      providers: ["gcp"],
      hybrid: false,
      feasible: true,
      totalScore: 80.52,
      rankPosition: 1,
      estimateStatus: "complete",
      monthlyCostINR: 9125,
      monthlyCostMinINR: 8395,
      monthlyCostMaxINR: 10220,
      costDisclaimer: "Illustrative demo estimate — not a provider quote.",
      costBreakdown: [],
      scoreDimensions: [
        {
          dimension: "cost",
          label: "Estimated Monthly Cost",
          rawWeight: 30,
          normalizedWeight: 0.3,
          rawValue: "₹9,125",
          unit: "INR/month",
          normalizedScore: 59.44,
          weightedContribution: 17.83,
          reasonText: "Bounded cost normalization",
        },
      ],
      explanations: [
        {
          kind: "ranking",
          reasonCode: "WEIGHTED_CRITERIA_SUMMARY",
          explanation: "Ranked #1 with lowest illustrative monthly INR cost.",
        },
      ],
      warnings: [],
      assumptions: ["Peak workload: 50 req/s"],
      sensitivityNotes: ["Ranking is conditional on the selected inputs and weights."],
      patternId: "single-gcp-web-api",
      graph: MOCK_GRAPH,
    },
  ],
  excludedCandidates: [
    {
      architectureId: "arch_excl_aws_azure",
      projectId: "demo-project-001",
      profileId: "prof_001",
      profileVersion: 2,
      name: "AWS + Azure Pairwise Hybrid",
      providers: ["aws", "azure"],
      hybrid: true,
      feasible: false,
      totalScore: null,
      rankPosition: null,
      estimateStatus: "incomplete",
      monthlyCostINR: 11200,
      monthlyCostMinINR: 10300,
      monthlyCostMaxINR: 13600,
      costDisclaimer: "Illustrative demo estimate — not a provider quote.",
      costBreakdown: [],
      scoreDimensions: [],
      explanations: [
        {
          kind: "exclusion",
          reasonCode: "UNKNOWN_REQUIRES_REVIEW",
          explanation: "Cross-cloud secret federation is unknown and cannot silently pass.",
        },
      ],
      warnings: [],
      assumptions: [],
      sensitivityNotes: [],
      patternId: null,
      graph: null,
    },
  ],
};

const MOCK_PROJECT_DETAIL: ProjectDetail = {
  projectId: "demo-project-001",
  name: "Sample REST API Platform",
  description: "Synthetic demo project",
  inputType: "sample",
  status: "recommended",
  environmentTag: "DEMO",
  retentionUntil: "2026-12-07T00:00:00Z",
  createdAt: "2026-12-06T00:00:00Z",
  updatedAt: "2026-12-06T00:00:00Z",
  latestProfileVersion: 2,
  latestProfileConfirmed: true,
  feasibleCandidateCount: 1,
  excludedCandidateCount: 1,
  latestSource: null,
  latestAnalysisRun: null,
  profiles: [
    {
      profileId: "prof_001",
      projectId: "demo-project-001",
      version: 2,
      isConfirmed: true,
      confirmedAt: "2026-12-06T00:00:00Z",
      workload: {
        peakRequestsPerSecond: 50,
        storageGB: 100,
        monthlyEgressGB: 200,
        preferredCountry: "IN",
        preferredRegionLabel: "India region",
        monthlyBudgetINR: 15000,
        budgetIsHardConstraint: false,
        availabilityPreference: "99.9%",
        availabilityMode: "preference",
        maxProviders: 2,
        allowedProviders: ["aws", "azure", "gcp"],
        hybridMarginThreshold: 5,
        security: ["encryption-at-rest", "encryption-in-transit", "managed-identity-or-secrets"],
        requiredCapabilities: ["compute", "relational-database", "object-storage"],
      },
      weights: MOCK_REC.weightsUsed,
      weightsDisclaimer: "Proposed parameter — not calibrated.",
      sourcesMap: { peakRequestsPerSecond: "demo-fixture" },
      notes: "Confirmed profile",
      createdAt: "2026-12-06T00:00:00Z",
    },
  ],
  architectures: [...MOCK_REC.feasibleCandidates, ...MOCK_REC.excludedCandidates],
};

const MOCK_ARTIFACT: ArtifactBundle = {
  artifactId: "art_123",
  architectureId: "arch_gcp_single",
  projectId: "demo-project-001",
  kind: "terraform",
  patternId: "single-gcp-web-api",
  supported: true,
  unsupportedReasons: [],
  files: {
    "main.tf": 'resource "google_cloud_run_v2_service" "api" {}',
    "variables.tf": 'variable "project_slug" {}',
    "outputs.tf": 'output "cloud_run_uri" {}',
    "versions.tf": 'terraform { required_version = ">= 1.6.0" }',
    "README.md": "# Review only",
    "validation-report.json": '{"result":"passed_static"}',
  },
  checksum: "abc123def456",
  banner: "Review only — no plan/apply/deployment.",
  validationReport: {
    reportId: "rep_1",
    artifactId: "art_123",
    result: "passed_static",
    cliExecuted: false,
    cliStatusMessage: "Static template checks only — Terraform CLI validation not run.",
    toolVersion: "static-iac-checker-1.0",
    checks: [
      {
        checkId: "CHK_ALLOWLIST_PATTERN",
        name: "Allowlisted template pattern",
        status: "passed",
        detail: "Pattern single-gcp-web-api is allowlisted.",
      },
    ],
    notes: ["Review only — no plan/apply/deployment."],
    createdAt: "2026-12-06T00:00:00Z",
  },
  createdAt: "2026-12-06T00:00:00Z",
};

const MOCK_CATALOGUE: CatalogueResponse = {
  catalogueVersion: "catalogue-demo-v1",
  fixtureOnly: true,
  notice: "Bounded curated catalogue covering six capability roles.",
  priceDisclaimer: "Illustrative demo estimate",
  providers: [{ providerId: "prov_gcp", code: "gcp", name: "Google Cloud", geography: "Global" }],
  regions: [],
  services: [
    {
      serviceId: "gcp_compute_cloudrun",
      provider: "gcp",
      providerName: "Google Cloud",
      role: "compute",
      name: "Google Cloud Run",
      supportedRegions: ["asia-south1"],
      supportedForTerraform: true,
      catalogueVersion: "catalogue-demo-v1",
      attributes: { sla_pct: 99.95, summary: "Managed serverless containers" },
      limitations: ["Cold starts if min-instances=0"],
      priceFixtures: [],
    },
  ],
};

const MOCK_IMPORT_JOB: ImportJob = {
  jobId: "job_zip_1",
  projectId: "demo-project-001",
  status: "completed",
  source: {
    sourceId: "src_1",
    projectId: "demo-project-001",
    kind: "zip",
    repoRef: "sample-app.zip",
    archiveHash: "deadbeef12345678",
    byteSize: 128,
    fileCount: 2,
    status: "inspected",
    inventory: [
      { path: "package.json", sizeBytes: 64, status: "inspected", reason: "Manifest dependency scan" },
    ],
    safetyChecks: [{ check: "path_traversal", passed: true, detail: "No unsafe paths detected." }],
    createdAt: "2026-12-06T00:00:00Z",
  },
  analysisRun: {
    runId: "run_1",
    projectId: "demo-project-001",
    sourceId: "src_1",
    analyzerVersion: "static-ast-v1",
    status: "completed",
    notice: "Static analysis hint — confirm before use.",
    summary: { fileCount: 2 },
    findings: [],
    createdAt: "2026-12-06T00:00:00Z",
  },
};

function setupFetchMock(overrides?: {
  authenticated?: boolean;
  confirmed?: boolean;
  uploadCaps?: UploadCapabilities;
  zipShouldFailOnce?: boolean;
  expiredOnRecommendations?: boolean;
  onRecalculate?: () => void;
  onDelete?: () => void;
  onLogout?: () => void;
  onLogin?: () => void;
  onRegister?: () => void;
  onDemoStart?: () => void;
}) {
  const authenticated = overrides?.authenticated ?? true;
  if (authenticated) {
    setStoredAuthToken(MOCK_AUTH_SESSION.accessToken);
  } else {
    setStoredAuthToken(null);
  }

  const confirmed = overrides?.confirmed ?? true;
  const projectDetail: ProjectDetail = {
    ...MOCK_PROJECT_DETAIL,
    latestProfileConfirmed: confirmed,
    profiles: [{ ...MOCK_PROJECT_DETAIL.profiles[0], isConfirmed: confirmed }],
  };
  const summary: ProjectSummary = { ...projectDetail };
  let zipAttempts = 0;

  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method || "GET").toUpperCase();

      const jsonResp = (data: unknown, status = 200) =>
        new Response(JSON.stringify(data), {
          status,
          headers: { "Content-Type": "application/json" },
        });

      if (url.endsWith("/health")) return jsonResp(MOCK_HEALTH);
      if (url.endsWith("/v1/uploads/capabilities")) {
        return jsonResp(overrides?.uploadCaps || MOCK_UPLOAD_CAPS);
      }
      if (url.endsWith("/v1/auth/me")) {
        return jsonResp(MOCK_AUTH_ME);
      }
      if (url.endsWith("/v1/auth/login") && method === "POST") {
        overrides?.onLogin?.();
        return jsonResp(MOCK_AUTH_SESSION);
      }
      if (url.endsWith("/v1/auth/register") && method === "POST") {
        overrides?.onRegister?.();
        return jsonResp(MOCK_AUTH_SESSION, 201);
      }
      if (url.endsWith("/v1/auth/demo") && method === "POST") {
        overrides?.onDemoStart?.();
        return jsonResp({
          ...MOCK_AUTH_SESSION,
          sessionKind: "demo",
          user: { ...MOCK_AUTH_USER, userId: "usr_demo_iso1", isDemo: true, name: "Demo Visitor" },
        }, 201);
      }
      if (url.endsWith("/v1/auth/logout") && method === "POST") {
        overrides?.onLogout?.();
        return new Response(null, { status: 204 });
      }
      if (url.endsWith("/v1/demo/load") && method === "POST") {
        return jsonResp(projectDetail, 201);
      }
      if (url.endsWith("/v1/projects") && method === "GET") return jsonResp([summary]);
      if (url.endsWith("/v1/projects/demo-project-001") && method === "GET")
        return jsonResp(projectDetail);
      if (url.endsWith("/v1/projects/demo-project-001") && method === "DELETE") {
        overrides?.onDelete?.();
        return new Response(null, { status: 204 });
      }
      if (url.endsWith("/v1/projects/demo-project-001/imports/zip") && method === "POST") {
        zipAttempts += 1;
        if (overrides?.zipShouldFailOnce && zipAttempts === 1) {
          return jsonResp({ error: { code: "UPLOAD_TRANSIENT", message: "Temporary upload interruption." } }, 502);
        }
        return jsonResp(MOCK_IMPORT_JOB);
      }
      if (url.endsWith("/v1/projects/demo-project-001/uploads/blob-init") && method === "POST") {
        return jsonResp({
          uploadId: "upl_test_1",
          pathname: "mcde-uploads/usr_test_001/demo-project-001/upl_test_1/large.zip",
          blobAccessMode: "private",
          maxArchiveBytes: 52428800,
          expiresAt: "2026-12-14T00:00:00Z",
        });
      }
      if (url.endsWith("/v1/projects/demo-project-001/uploads/blob-ingest") && method === "POST") {
        return jsonResp(MOCK_IMPORT_JOB);
      }
      if (url.endsWith("/v1/projects/demo-project-001/recommendations") && method === "POST") {
        if (overrides?.expiredOnRecommendations) {
          return jsonResp({ error: { code: "SESSION_EXPIRED", message: "Session expired." } }, 401);
        }
        overrides?.onRecalculate?.();
        return jsonResp(MOCK_REC);
      }
      if (url.endsWith("/v1/projects/demo-project-001/requirement-profiles") && method === "PUT") {
        return jsonResp({ ...MOCK_PROJECT_DETAIL.profiles[0], version: 3, isConfirmed: true });
      }
      if (url.includes("/v1/architectures/") && url.endsWith("/graph")) {
        return jsonResp(MOCK_GRAPH);
      }
      if (url.includes("/v1/architectures/") && url.endsWith("/terraform")) {
        return jsonResp(MOCK_ARTIFACT, 201);
      }
      if (url.includes("/v1/artifacts/") && url.endsWith("/download")) {
        return new Response(new Blob(["PK\x05\x06"], { type: "application/zip" }), { status: 200 });
      }
      if (url.includes("/v1/catalogue")) return jsonResp(MOCK_CATALOGUE);
      return jsonResp({}, 404);
    })
  );
}

function renderAt(initialRoute: string) {
  return render(
    <MemoryRouter initialEntries={[initialRoute]}>
      <WorkspaceProvider>
        <AppRoutes />
      </WorkspaceProvider>
    </MemoryRouter>
  );
}

describe("Multi-Cloud Decision Engine UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    setStoredAuthToken(null);
  });

  it("renders Overview page with exact approved title and primary demo CTA", async () => {
    setupFetchMock();
    renderAt("/");
    expect(
      await screen.findByText(/Multi-Cloud Decision Engine: An Explainable Cloud Architecture/i)
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Load Demo Project/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Open navigation menu/i })).toBeInTheDocument();
  });

  it("blocks recommendation generation when profile is unconfirmed and allows confirmation", async () => {
    setupFetchMock({ confirmed: false });
    const user = userEvent.setup();
    renderAt("/projects/demo-project-001/requirements");

    const genBtn = await screen.findByRole("button", { name: /Generate Recommendations/i });
    expect(genBtn).toBeDisabled();

    const confirmBtn = screen.getByRole("button", { name: /Confirm Requirements Profile/i });
    await user.click(confirmBtn);
    await waitFor(() => {
      expect(screen.getByText(/Profile v3 confirmed/i)).toBeInTheDocument();
    });
  });

  it("displays excluded candidates with reason codes and triggers weight recalculation", async () => {
    const onRecalc = vi.fn();
    setupFetchMock({ onRecalculate: onRecalc });
    const user = userEvent.setup();
    renderAt("/projects/demo-project-001/results");

    expect(await screen.findByText(/AWS \+ Azure Pairwise Hybrid/i)).toBeInTheDocument();
    expect(screen.getByText(/\[UNKNOWN_REQUIRES_REVIEW\]/i)).toBeInTheDocument();

    const recalcBtn = screen.getByRole("button", { name: /Recalculate/i });
    await user.click(recalcBtn);
    await waitFor(() => expect(onRecalc).toHaveBeenCalledTimes(1));
  });

  it("synchronizes graph selection across accessible list and 2D/3D tabs", async () => {
    setupFetchMock();
    const user = userEvent.setup();
    renderAt("/projects/demo-project-001/studio/arch_gcp_single");

    expect(await screen.findByText(/Accessible Node & Edge Index/i)).toBeInTheDocument();
    const dbButton = screen.getByRole("button", { name: /Cloud SQL for PostgreSQL/i });
    await user.click(dbButton);

    expect(screen.getByText(/Selected ID: node_db/i)).toBeInTheDocument();

    // Switch to 3D tab (gracefully falls back if WebGL is absent in jsdom) while keeping selected ID
    const tab3d = screen.getByRole("tab", { name: /3D View/i });
    await user.click(tab3d);
    expect(screen.getByText(/Selected ID: node_db/i)).toBeInTheDocument();
  });

  it("generates review-only Terraform preview, shows CLI limitation, and download link", async () => {
    setupFetchMock();
    const user = userEvent.setup();
    renderAt("/projects/demo-project-001/terraform/arch_gcp_single");

    const genBtn = await screen.findByRole("button", { name: /Generate & Validate/i });
    await user.click(genBtn);

    const cliMessages = await screen.findAllByText(
      /Static template checks only — Terraform CLI validation not run\./i
    );
    expect(cliMessages.length).toBeGreaterThanOrEqual(1);
    const dlLink = screen.getByRole("link", { name: /Download ZIP Bundle/i });
    expect(dlLink).toHaveAttribute("href", expect.stringContaining("/v1/artifacts/art_123/download"));
  });

  it("prompts confirmation dialog before deleting project", async () => {
    const onDelete = vi.fn();
    setupFetchMock({ onDelete });
    const user = userEvent.setup();
    renderAt("/projects");

    const delBtn = await screen.findByRole("button", { name: /Delete Sample REST API Platform/i });
    await user.click(delBtn);

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    const confirmDelete = screen.getByRole("button", { name: /^Delete Project$/i });
    await user.click(confirmDelete);
    await waitFor(() => expect(onDelete).toHaveBeenCalledTimes(1));
  });

  it("renders Compare Architectures, Service Catalogue, and Research & About pages cleanly", async () => {
    setupFetchMock();
    renderAt("/projects/demo-project-001/compare");
    expect(await screen.findByText(/Compare Feasible Architectures/i)).toBeInTheDocument();

    renderAt("/catalogue");
    expect(await screen.findByText(/Google Cloud Run/i)).toBeInTheDocument();

    renderAt("/about");
    expect(await screen.findByText(/traditional narrative review of 25 peer-reviewed/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Dr\. Vipin Kumar Jaiswal/i).length).toBeGreaterThanOrEqual(1);
  });

  it("gates protected workspace routes when unauthenticated and supports registration & isolated demo sign-in", async () => {
    const onRegister = vi.fn();
    setupFetchMock({ authenticated: false, onRegister });
    const user = userEvent.setup();
    renderAt("/projects");

    expect(await screen.findByText(/Sign In to Decision Engine/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Start Isolated Demo Session/i })).toBeInTheDocument();

    const registerTab = screen.getByRole("tab", { name: /Create Account/i });
    await user.click(registerTab);

    await user.type(screen.getByLabelText(/Full Name/i), "Pratham Gupta");
    await user.type(screen.getByLabelText(/Email Address/i), "pratham@example.com");
    await user.type(screen.getByLabelText(/^Password$/i), "SecurePass123");
    await user.click(screen.getByRole("button", { name: /^Create Account$/i }));

    await waitFor(() => expect(onRegister).toHaveBeenCalledTimes(1));
    expect(
      await screen.findByRole("heading", { name: /Sample REST API Platform/i })
    ).toBeInTheDocument();
  });

  it("starts an isolated demo session cleanly from the Overview CTA", async () => {
    const onDemoStart = vi.fn();
    setupFetchMock({ authenticated: false, onDemoStart });
    const user = userEvent.setup();
    renderAt("/");

    const demoBtn = await screen.findByRole("button", { name: /Load Demo Project/i });
    await user.click(demoBtn);
    await waitFor(() => expect(onDemoStart).toHaveBeenCalledTimes(1));
    expect(await screen.findByText(/Review Static Findings/i)).toBeInTheDocument();
  });

  it("supports sign-out and clears expired sessions automatically on 401", async () => {
    const onLogout = vi.fn();
    setupFetchMock({ onLogout });
    const user = userEvent.setup();
    renderAt("/projects");

    const userMenu = await screen.findByRole("button", { name: /Test Architect/i });
    await user.click(userMenu);
    const signOutBtn = screen.getByRole("button", { name: /Sign Out/i });
    await user.click(signOutBtn);
    await waitFor(() => expect(onLogout).toHaveBeenCalledTimes(1));

    // Re-test 401 expired session reset
    setupFetchMock({ expiredOnRecommendations: true });
    renderAt("/projects/demo-project-001/results");
    const recalcBtn = await screen.findByRole("button", { name: /Recalculate/i });
    await user.click(recalcBtn);
    await waitFor(() => {
      expect(screen.getByText(/Sign In to Decision Engine/i)).toBeInTheDocument();
    });
  });

  it("supports ZIP upload retry on failure and direct-to-Blob flow when enabled", async () => {
    setupFetchMock({
      zipShouldFailOnce: true,
      uploadCaps: {
        ...MOCK_UPLOAD_CAPS,
        isServerless: true,
        maxDirectZipMB: 4.0,
        directBlobUploadEnabled: false,
      },
    });
    const user = userEvent.setup();
    renderAt("/projects/demo-project-001/intake");

    const zipTab = await screen.findByRole("tab", { name: /ZIP Upload/i });
    await user.click(zipTab);

    expect(await screen.findByText(/BLOB_READ_WRITE_TOKEN/i)).toBeInTheDocument();

    const fileInput = document.getElementById("zip-file-input") as HTMLInputElement;
    const smallZip = new File(["PK\x03\x04content"], "repo.zip", { type: "application/zip" });
    await user.upload(fileInput, smallZip);
    await user.click(screen.getByRole("button", { name: /Validate & Inspect ZIP/i }));

    // First attempt fails -> Retry alert appears; second succeeds
    expect(await screen.findByRole("alert")).toHaveTextContent(/Temporary upload interruption/i);
    await user.click(screen.getByRole("button", { name: /Retry Upload/i }));
    await waitFor(() => expect(screen.queryByRole("alert")).not.toBeInTheDocument());
  });

  it("routes oversized ZIP archives through Vercel Blob direct upload when configured", async () => {
    setupFetchMock({
      uploadCaps: {
        ...MOCK_UPLOAD_CAPS,
        isServerless: true,
        maxDirectZipMB: 0.00001, // Force Blob path for tiny synthetic File in jsdom
        maxSynopsisTargetMB: 50,
        directBlobUploadEnabled: true,
        blobAccessMode: "private",
      },
    });
    const user = userEvent.setup();
    renderAt("/projects/demo-project-001/intake");

    await user.click(await screen.findByRole("tab", { name: /ZIP Upload/i }));
    expect(screen.getByText(/Larger archives up to 50 MB route automatically/i)).toBeInTheDocument();

    const fileInput = document.getElementById("zip-file-input") as HTMLInputElement;
    const largeZip = new File(["PK\x03\x04large-mock-archive-bytes"], "large-repo.zip", {
      type: "application/zip",
    });
    await user.upload(fileInput, largeZip);
    await user.click(screen.getByRole("button", { name: /Validate & Inspect ZIP/i }));

    await waitFor(() => {
      expect(screen.getByText(/ZIP archive inspected safely/i)).toBeInTheDocument();
    });
  });
});
