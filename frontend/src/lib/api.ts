import { upload as vercelBlobUpload } from "@vercel/blob/client";
import type {
  AnalysisRun,
  ArchitectureCandidate,
  ArchitectureGraph,
  ArtifactBundle,
  AuthMe,
  AuthSession,
  BlobUploadInit,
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
  UploadProgressInfo,
  WorkloadSpec,
} from "../types/domain";

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000"
).replace(/\/+$/, "");

const AUTH_STORAGE_KEY = "mcde_auth_token";
let inMemoryToken: string | null = null;
let unauthorizedListener: (() => void) | null = null;

export function setUnauthorizedListener(listener: (() => void) | null): void {
  unauthorizedListener = listener;
}

export function getStoredAuthToken(): string | null {
  if (inMemoryToken) return inMemoryToken;
  try {
    const val = window.localStorage.getItem(AUTH_STORAGE_KEY);
    if (val) {
      inMemoryToken = val;
      return val;
    }
  } catch {
    // Ignore storage restriction errors in sandboxed frames
  }
  return null;
}

export function setStoredAuthToken(token: string | null): void {
  inMemoryToken = token;
  try {
    if (token) {
      window.localStorage.setItem(AUTH_STORAGE_KEY, token);
    } else {
      window.localStorage.removeItem(AUTH_STORAGE_KEY);
    }
  } catch {
    // Ignore storage restriction errors
  }
}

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

function buildAuthHeaders(extra?: HeadersInit, omitAuth = false): Headers {
  const headers = new Headers(extra);
  if (!omitAuth) {
    const token = getStoredAuthToken();
    if (token && !headers.has("Authorization")) {
      headers.set("Authorization", `Bearer ${token}`);
    }
  }
  return headers;
}

function parseErrorResponse(status: number, body: unknown): ApiError {
  const errObj =
    body && typeof body === "object" && "error" in body
      ? (body as { error: { code?: string; message?: string; details?: Record<string, unknown> } }).error
      : null;
  if (status === 401 && unauthorizedListener) {
    setStoredAuthToken(null);
    unauthorizedListener();
  }
  return new ApiError(
    errObj?.code || `HTTP_${status}`,
    errObj?.message || `API request failed with status ${status}.`,
    status,
    errObj?.details || {}
  );
}

async function requestJson<T>(
  path: string,
  init?: RequestInit,
  options?: { omitAuth?: boolean }
): Promise<T> {
  const url = `${API_BASE_URL}${path}`;
  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      headers: buildAuthHeaders(init?.headers, options?.omitAuth),
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError("REQUEST_ABORTED", "Upload or request was cancelled.", 0);
    }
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
    throw parseErrorResponse(response.status, body);
  }

  return body as T;
}

function uploadMultipartWithProgress(
  url: string,
  formData: FormData,
  onProgress?: (p: UploadProgressInfo) => void,
  signal?: AbortSignal
): Promise<ImportJob> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", url, true);
    const token = getStoredAuthToken();
    if (token) {
      xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    }

    if (onProgress) {
      xhr.upload.onprogress = (evt) => {
        if (evt.lengthComputable && evt.total > 0) {
          onProgress({
            loaded: evt.loaded,
            total: evt.total,
            percentage: Math.min(100, Math.round((evt.loaded / evt.total) * 100)),
          });
        }
      };
    }

    xhr.onload = () => {
      let body: unknown = null;
      try {
        body = xhr.responseText ? JSON.parse(xhr.responseText) : null;
      } catch {
        body = null;
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        onProgress?.({ loaded: 1, total: 1, percentage: 100 });
        resolve(body as ImportJob);
      } else {
        reject(parseErrorResponse(xhr.status, body));
      }
    };

    xhr.onerror = () => {
      reject(
        new ApiError(
          "NETWORK_UNREACHABLE",
          `Could not reach the backend API at ${API_BASE_URL}.`,
          0
        )
      );
    };

    xhr.onabort = () => {
      reject(new ApiError("REQUEST_ABORTED", "Upload cancelled by user.", 0));
    };

    if (signal) {
      if (signal.aborted) {
        xhr.abort();
        return;
      }
      signal.addEventListener("abort", () => xhr.abort(), { once: true });
    }

    xhr.send(formData);
  });
}

export const api = {
  getHealth: () => requestJson<HealthStatus>("/health", undefined, { omitAuth: true }),

  getUploadCapabilities: () =>
    requestJson<UploadCapabilities>("/v1/uploads/capabilities", undefined, { omitAuth: true }),

  register: (payload: { name: string; email: string; password: string }) =>
    requestJson<AuthSession>(
      "/v1/auth/register",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
      { omitAuth: true }
    ),

  login: (payload: { email: string; password: string }) =>
    requestJson<AuthSession>(
      "/v1/auth/login",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
      { omitAuth: true }
    ),

  startDemoSession: () =>
    requestJson<AuthSession>("/v1/auth/demo", { method: "POST" }, { omitAuth: true }),

  getMe: () => requestJson<AuthMe>("/v1/auth/me"),

  logout: () => requestJson<void>("/v1/auth/logout", { method: "POST" }),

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

  importZip: async (
    projectId: string,
    file: File,
    options?: {
      onProgress?: (p: UploadProgressInfo) => void;
      signal?: AbortSignal;
    }
  ): Promise<ImportJob> => {
    const formData = new FormData();
    formData.append("file", file);
    const path = `/v1/projects/${encodeURIComponent(projectId)}/imports/zip`;

    // Use fetch in Vitest/jsdom test runs so global fetch mocks intercept seamlessly; use XHR in browsers for upload progress.
    if (import.meta.env.MODE === "test" || typeof XMLHttpRequest === "undefined" || !options?.onProgress) {
      options?.onProgress?.({ loaded: 0, total: file.size, percentage: 15 });
      const res = await requestJson<ImportJob>(path, {
        method: "POST",
        body: formData,
        signal: options?.signal,
      });
      options?.onProgress?.({ loaded: file.size, total: file.size, percentage: 100 });
      return res;
    }

    return uploadMultipartWithProgress(
      `${API_BASE_URL}${path}`,
      formData,
      options.onProgress,
      options.signal
    );
  },

  initBlobUpload: (
    projectId: string,
    payload: { filename: string; sizeBytes: number; contentType: string }
  ) =>
    requestJson<BlobUploadInit>(
      `/v1/projects/${encodeURIComponent(projectId)}/uploads/blob-init`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    ),

  ingestBlobUpload: (
    projectId: string,
    payload: { uploadId: string; pathname: string; blobUrl: string }
  ) =>
    requestJson<ImportJob>(
      `/v1/projects/${encodeURIComponent(projectId)}/uploads/blob-ingest`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    ),

  importZipViaBlob: async (
    projectId: string,
    file: File,
    options?: {
      onStage?: (stage: "authorizing" | "uploading" | "ingesting") => void;
      onProgress?: (p: UploadProgressInfo) => void;
      signal?: AbortSignal;
    }
  ): Promise<ImportJob> => {
    options?.onStage?.("authorizing");
    options?.onProgress?.({ loaded: 0, total: file.size, percentage: 0 });
    const contentType = file.type || "application/zip";
    const init = await api.initBlobUpload(projectId, {
      filename: file.name,
      sizeBytes: file.size,
      contentType,
    });

    options?.onStage?.("uploading");
    const token = getStoredAuthToken();
    const putResult = await vercelBlobUpload(init.pathname, file, {
      access: init.blobAccessMode,
      contentType,
      handleUploadUrl: `${API_BASE_URL}/v1/projects/${encodeURIComponent(projectId)}/uploads/blob-token`,
      clientPayload: JSON.stringify({
        uploadId: init.uploadId,
        sizeBytes: file.size,
        contentType,
        filename: file.name,
      }),
      headers: token ? { Authorization: `Bearer ${token}` } : undefined,
      multipart: file.size > 4 * 1024 * 1024,
      abortSignal: options?.signal,
      onUploadProgress: (evt) => {
        options?.onProgress?.({
          loaded: evt.loaded,
          total: evt.total,
          percentage: Math.min(100, Math.round(evt.percentage)),
        });
      },
    });

    options?.onStage?.("ingesting");
    return api.ingestBlobUpload(projectId, {
      uploadId: init.uploadId,
      pathname: putResult.pathname,
      blobUrl: putResult.url,
    });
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

  downloadArtifactZip: async (artifactId: string, fallbackFilename = "terraform-review-only.zip"): Promise<void> => {
    const url = api.getArtifactDownloadUrl(artifactId);
    const response = await fetch(url, {
      method: "GET",
      headers: buildAuthHeaders(),
    });
    if (!response.ok) {
      let body: unknown = null;
      try {
        body = await response.json();
      } catch {
        body = null;
      }
      throw parseErrorResponse(response.status, body);
    }
    const blob = await response.blob();
    const disposition = response.headers.get("content-disposition") || "";
    const match = disposition.match(/filename="([^"]+)"/i);
    const filename = match?.[1] || fallbackFilename;
    const objectUrl = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = objectUrl;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
  },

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
    return requestJson<CatalogueResponse>(
      `/v1/catalogue${qs ? `?${qs}` : ""}`,
      undefined,
      { omitAuth: true }
    );
  },
};
