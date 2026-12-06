import { describe, expect, it, vi, beforeEach } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { WorkspaceProvider } from "../context/WorkspaceContext";
import { AppRoutes } from "../App";
import type {
  ArtifactBundle,
  CatalogueResponse,
  HealthStatus,
  ProjectDetail,
  ProjectSummary,
  RecommendationSet,
} from "../types/domain";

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

function setupFetchMock(overrides?: { confirmed?: boolean; onRecalculate?: () => void; onDelete?: () => void }) {
  const confirmed = overrides?.confirmed ?? true;
  const projectDetail: ProjectDetail = {
    ...MOCK_PROJECT_DETAIL,
    latestProfileConfirmed: confirmed,
    profiles: [{ ...MOCK_PROJECT_DETAIL.profiles[0], isConfirmed: confirmed }],
  };
  const summary: ProjectSummary = { ...projectDetail };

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
      if (url.endsWith("/v1/projects") && method === "GET") return jsonResp([summary]);
      if (url.endsWith("/v1/projects/demo-project-001") && method === "GET")
        return jsonResp(projectDetail);
      if (url.endsWith("/v1/projects/demo-project-001") && method === "DELETE") {
        overrides?.onDelete?.();
        return new Response(null, { status: 204 });
      }
      if (url.endsWith("/v1/projects/demo-project-001/recommendations") && method === "POST") {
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
});
