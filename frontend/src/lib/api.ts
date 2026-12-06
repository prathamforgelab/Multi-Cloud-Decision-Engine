import type {
  AnalysisRun,
  ArchitectureCandidate,
  ArchitectureGraph,
  ArtifactBundle,
  CatalogueResponse,
  Finding,
  FindingUserStatus,
  HealthStatus,
  ImportJob,
  InputType,
  ProjectDetail,
  ProjectSummary,
  RecommendationSet,
  RequirementProfile,
  ScoringWeights,
  UploadCapabilities,
  WorkloadSpec,
} from "../types/domain";

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000"
).replace(/\/+$/, "");

export class ApiError extends Error {
  code: string;
  status: number;
  details: Record<string, unknown>;

  constructor(
    code: string,
    message: string,
    status: number,
    details: Record<string, unknown> = {}
  ) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.details = details;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${API_BASE_URL}${path}`;
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch {
    throw new ApiError(
      "NETWORK_UNREACHABLE",
      `Could not reach the backend API at ${API_BASE_URL}. Verify the FastAPI server is running.`,
      0
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }

  let body: unknown = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    body = await response.json();
  }

  if (!response.ok) {
    const errObj =
      body && typeof body === "object" && "error" in body
        ? (body as { error: { code?: string; message?: string; details?: Record<string, unknown> } }).error
        : null;
    throw new ApiError(
      errObj?.code || `HTTP_${response.status}`,
      errObj?.message || `API request failed with status ${response.status}.`,
      response.status,
      errObj?.details || {}
    );
  }

  return body as T;
}

export const api = {
  getHealth: () => requestJson<HealthStatus>("/health"),

  getUploadCapabilities: () =>
    requestJson<UploadCapabilities>("/v1/uploads/capabilities"),

  loadDemoProject: () =>
    requestJson<ProjectDetail>("/v1/demo/load", { method: "POST" }),

  listProjects: () => requestJson<ProjectSummary[]>("/v1/projects"),

  createProject: (payload: {
    name: string;
    description: string;
    inputType: InputType;
  }) =>
    requestJson<ProjectDetail>("/v1/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  getProject: (projectId: string) =>
    requestJson<ProjectDetail>(`/v1/projects/${encodeURIComponent(projectId)}`),

  deleteProject: (projectId: string) =>
    requestJson<void>(`/v1/projects/${encodeURIComponent(projectId)}`, {
      method: "DELETE",
    }),

  importGithub: (
    projectId: string,
    payload: {
      mode: "sample" | "public_repo";
      repoUrl?: string;
      branch?: string;
      readOnlyToken?: string;
    }
  ) =>
    requestJson<ImportJob>(
      `/v1/projects/${encodeURIComponent(projectId)}/imports/github`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    ),

  importZip: (projectId: string, file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return requestJson<ImportJob>(
      `/v1/projects/${encodeURIComponent(projectId)}/imports/zip`,
      {
        method: "POST",
        body: formData,
      }
    );
  },

  getAnalysisRun: (projectId: string, runId = "latest") =>
    requestJson<AnalysisRun>(
      `/v1/projects/${encodeURIComponent(projectId)}/analysis-runs/${encodeURIComponent(runId)}`
    ),

  updateFinding: (
    projectId: string,
    findingId: string,
    payload: {
      userStatus: FindingUserStatus;
      label?: string;
      capability?: string;
      editedNotes?: string;
    }
  ) =>
    requestJson<Finding>(
      `/v1/projects/${encodeURIComponent(projectId)}/findings/${encodeURIComponent(findingId)}`,
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    ),

  upsertRequirementProfile: (
    projectId: string,
    payload: {
      workload: WorkloadSpec;
      weights: ScoringWeights;
      sourcesMap: Record<string, "inferred" | "user-entered" | "demo-fixture">;
      notes: string;
      confirm: boolean;
    }
  ) =>
    requestJson<RequirementProfile>(
      `/v1/projects/${encodeURIComponent(projectId)}/requirement-profiles`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    ),

  runRecommendations: (
    projectId: string,
    payload: {
      profileVersion?: number;
      weightsOverride?: ScoringWeights;
      previousTopArchitectureName?: string;
    } = {}
  ) =>
    requestJson<RecommendationSet>(
      `/v1/projects/${encodeURIComponent(projectId)}/recommendations`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    ),

  listArchitectures: (projectId: string) =>
    requestJson<ArchitectureCandidate[]>(
      `/v1/projects/${encodeURIComponent(projectId)}/architectures`
    ),

  getArchitectureGraph: (architectureId: string) =>
    requestJson<ArchitectureGraph>(
      `/v1/architectures/${encodeURIComponent(architectureId)}/graph`
    ),

  generateTerraform: (architectureId: string, projectSlug: string) =>
    requestJson<ArtifactBundle>(
      `/v1/architectures/${encodeURIComponent(architectureId)}/terraform`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ projectSlug }),
      }
    ),

  getValidationReport: (artifactId: string) =>
    requestJson<ArtifactBundle>(
      `/v1/artifacts/${encodeURIComponent(artifactId)}/validation-report`
    ),

  getArtifactDownloadUrl: (artifactId: string) =>
    `${API_BASE_URL}/v1/artifacts/${encodeURIComponent(artifactId)}/download`,

  getCatalogue: (params: {
    provider?: string;
    role?: string;
    region?: string;
    terraform_only?: boolean;
    search?: string;
  } = {}) => {
    const query = new URLSearchParams();
    if (params.provider) query.set("provider", params.provider);
    if (params.role) query.set("role", params.role);
    if (params.region) query.set("region", params.region);
    if (params.terraform_only) query.set("terraform_only", "true");
    if (params.search) query.set("search", params.search);
    const qs = query.toString();
    return requestJson<CatalogueResponse>(`/v1/catalogue${qs ? `?${qs}` : ""}`);
  },
};
