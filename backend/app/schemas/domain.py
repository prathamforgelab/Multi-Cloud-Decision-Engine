"""Typed Pydantic schemas for API requests, responses, and domain objects."""

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

ProviderCode = Literal["aws", "azure", "gcp"]
CapabilityRole = Literal[
    "compute",
    "relational-database",
    "object-storage",
    "networking-ingress",
    "identity-access",
    "observability",
]
InputType = Literal["sample", "github", "zip", "manual"]
FindingUserStatus = Literal["needs_confirmation", "confirmed", "edited", "dismissed"]
AvailabilityTarget = Literal["99.0%", "99.9%", "99.95%", "99.99%"]


class ProjectCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    description: str = Field(default="", max_length=1000)
    inputType: InputType = "sample"

    @field_validator("name")
    @classmethod
    def validate_project_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Project name must contain at least 2 non-whitespace characters.")
        return cleaned

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str) -> str:
        return value.strip()


class AuthRegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@", 1)[-1] or any(ch.isspace() for ch in cleaned):
            raise ValueError("Enter a valid email address.")
        return cleaned

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Name must contain at least 2 characters.")
        return cleaned

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        if len(value) < 8:
            raise ValueError("Password must be at least 8 characters long.")
        if not any(ch.isalpha() for ch in value) or not any(ch.isdigit() for ch in value):
            raise ValueError("Password must include at least one letter and one digit.")
        return value


class AuthLoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_login_email(cls, value: str) -> str:
        return value.strip().lower()


class AuthUserResponse(BaseModel):
    userId: str
    email: str
    name: str
    isDemo: bool


class AuthSessionResponse(BaseModel):
    accessToken: str
    tokenType: Literal["Bearer"] = "Bearer"
    expiresAt: datetime
    sessionKind: Literal["user", "demo"]
    user: AuthUserResponse


class AuthMeResponse(AuthUserResponse):
    sessionKind: Literal["user", "demo"]
    expiresAt: datetime


class BlobUploadInitRequest(BaseModel):
    filename: str = Field(..., min_length=5, max_length=240)
    sizeBytes: int = Field(..., gt=0)
    contentType: str = Field(default="application/zip", max_length=128)


class BlobUploadInitResponse(BaseModel):
    uploadId: str
    pathname: str
    blobAccessMode: Literal["private", "public"]
    maxArchiveBytes: int
    expiresAt: datetime


class BlobTokenPayload(BaseModel):
    pathname: str = Field(..., min_length=1, max_length=512)
    clientPayload: Optional[str] = None
    multipart: bool = False


class BlobTokenExchangeRequest(BaseModel):
    type: Literal["blob.generate-client-token"]
    payload: BlobTokenPayload


class BlobTokenExchangeResponse(BaseModel):
    type: Literal["blob.generate-client-token"] = "blob.generate-client-token"
    clientToken: str


class BlobIngestRequest(BaseModel):
    uploadId: str = Field(..., min_length=4, max_length=64)
    pathname: str = Field(..., min_length=1, max_length=512)
    blobUrl: str = Field(..., min_length=10, max_length=1024)


class GitHubImportRequest(BaseModel):
    mode: Literal["sample", "public_repo"] = "sample"
    repoUrl: Optional[str] = Field(default=None, max_length=300)
    branch: str = Field(default="main", min_length=1, max_length=120)
    readOnlyToken: Optional[str] = Field(default=None, max_length=300)


class FileInventoryEntry(BaseModel):
    path: str
    sizeBytes: int
    status: Literal["inspected", "ignored", "rejected"]
    reason: str


class SafetyCheckResult(BaseModel):
    check: str
    passed: bool
    detail: str


class SourceSummary(BaseModel):
    sourceId: str
    projectId: str
    kind: str
    repoRef: Optional[str] = None
    archiveHash: Optional[str] = None
    byteSize: int
    fileCount: int
    status: str
    inventory: list[FileInventoryEntry] = Field(default_factory=list)
    safetyChecks: list[SafetyCheckResult] = Field(default_factory=list)
    createdAt: datetime


class FindingResponse(BaseModel):
    findingId: str
    componentId: str
    componentName: str
    capability: CapabilityRole
    label: str
    evidencePath: str
    evidenceExcerptSanitized: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    ruleId: str
    analyzerVersion: str
    userStatus: FindingUserStatus
    warning: str
    editedNotes: Optional[str] = None


class FindingUpdateRequest(BaseModel):
    userStatus: FindingUserStatus
    label: Optional[str] = Field(default=None, min_length=2, max_length=160)
    capability: Optional[CapabilityRole] = None
    editedNotes: Optional[str] = Field(default=None, max_length=500)

    @field_validator("label")
    @classmethod
    def validate_optional_label(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Label must contain at least 2 non-whitespace characters.")
        return cleaned


class AnalysisRunResponse(BaseModel):
    runId: str
    projectId: str
    sourceId: Optional[str] = None
    analyzerVersion: str
    status: str
    notice: str = "Static analysis hint — confirm before use. Imported code was not executed."
    summary: dict[str, Any] = Field(default_factory=dict)
    findings: list[FindingResponse] = Field(default_factory=list)
    source: Optional[SourceSummary] = None
    createdAt: datetime


class ImportJobResponse(BaseModel):
    jobId: str
    projectId: str
    status: str
    source: SourceSummary
    analysisRun: AnalysisRunResponse


class WorkloadSpec(BaseModel):
    peakRequestsPerSecond: int = Field(..., ge=1, le=50000)
    storageGB: int = Field(..., ge=1, le=100000)
    monthlyEgressGB: int = Field(..., ge=0, le=500000)
    preferredCountry: Literal["IN", "US", "ANY"] = "IN"
    preferredRegionLabel: str = Field(
        default="India region (where supported by fixture)", max_length=160
    )
    monthlyBudgetINR: int = Field(..., ge=500, le=10000000)
    budgetIsHardConstraint: bool = False
    availabilityPreference: AvailabilityTarget = "99.9%"
    availabilityMode: Literal["preference", "hard_requirement"] = "preference"
    maxProviders: int = Field(default=2, ge=1, le=2)
    allowedProviders: list[ProviderCode] = Field(
        default_factory=lambda: ["aws", "azure", "gcp"], min_length=1
    )
    hybridMarginThreshold: float = Field(default=5.0, ge=0.0, le=30.0)
    security: list[str] = Field(
        default_factory=lambda: [
            "encryption-at-rest",
            "encryption-in-transit",
            "managed-identity-or-secrets",
        ]
    )
    requiredCapabilities: list[CapabilityRole] = Field(
        default_factory=lambda: [
            "compute",
            "relational-database",
            "object-storage",
            "networking-ingress",
            "identity-access",
            "observability",
        ]
    )

    @field_validator("allowedProviders")
    @classmethod
    def deduplicate_providers(cls, value: list[ProviderCode]) -> list[ProviderCode]:
        seen: list[ProviderCode] = []
        for item in value:
            if item not in seen:
                seen.append(item)
        if not seen:
            raise ValueError("At least one cloud provider must be allowed.")
        return seen

    @field_validator("security")
    @classmethod
    def normalize_security(cls, value: list[str]) -> list[str]:
        seen: list[str] = []
        for item in value:
            cleaned = item.strip()
            if cleaned and cleaned not in seen:
                seen.append(cleaned)
        return seen

    @field_validator("requiredCapabilities")
    @classmethod
    def deduplicate_capabilities(cls, value: list[CapabilityRole]) -> list[CapabilityRole]:
        seen: list[CapabilityRole] = []
        for item in value:
            if item not in seen:
                seen.append(item)
        return seen


class ScoringWeights(BaseModel):
    cost: float = Field(default=30.0, ge=0.0, le=100.0)
    capabilityFit: float = Field(default=25.0, ge=0.0, le=100.0)
    reliability: float = Field(default=15.0, ge=0.0, le=100.0)
    securityAlignment: float = Field(default=15.0, ge=0.0, le=100.0)
    regionalPerformanceFit: float = Field(default=10.0, ge=0.0, le=100.0)
    operationalSimplicity: float = Field(default=5.0, ge=0.0, le=100.0)

    @model_validator(mode="after")
    def ensure_positive_total(self) -> "ScoringWeights":
        total = (
            self.cost
            + self.capabilityFit
            + self.reliability
            + self.securityAlignment
            + self.regionalPerformanceFit
            + self.operationalSimplicity
        )
        if total <= 0:
            raise ValueError("At least one scoring weight must be greater than zero.")
        return self

    def normalized_map(self) -> dict[str, float]:
        raw = {
            "cost": self.cost,
            "capabilityFit": self.capabilityFit,
            "reliability": self.reliability,
            "securityAlignment": self.securityAlignment,
            "regionalPerformanceFit": self.regionalPerformanceFit,
            "operationalSimplicity": self.operationalSimplicity,
        }
        total = sum(raw.values())
        if total <= 0:
            raise ValueError("At least one scoring weight must be greater than zero.")
        return {k: v / total for k, v in raw.items()}


class RequirementProfileUpsertRequest(BaseModel):
    workload: WorkloadSpec
    weights: ScoringWeights = Field(default_factory=ScoringWeights)
    sourcesMap: dict[str, Literal["inferred", "user-entered", "demo-fixture"]] = Field(
        default_factory=dict
    )
    notes: str = Field(default="", max_length=2000)
    confirm: bool = False


class RequirementProfileResponse(BaseModel):
    profileId: str
    projectId: str
    version: int
    isConfirmed: bool
    confirmedAt: Optional[datetime] = None
    workload: WorkloadSpec
    weights: ScoringWeights
    weightsDisclaimer: str = (
        "Proposed parameter — not calibrated. Ranking is conditional on the selected inputs and weights."
    )
    sourcesMap: dict[str, str] = Field(default_factory=dict)
    notes: str
    createdAt: datetime


class RecommendationRunRequest(BaseModel):
    profileVersion: Optional[int] = None
    weightsOverride: Optional[ScoringWeights] = None
    previousTopArchitectureName: Optional[str] = None


class CostLineItem(BaseModel):
    meter: str
    serviceName: str
    provider: ProviderCode
    region: str
    unit: str
    quantityAssumption: str
    unitPriceINR: Optional[float] = None
    monthlyINR: Optional[float] = None
    status: Literal["modeled", "unknown"] = "modeled"
    effectiveDate: str = "2026-01-15"
    sourceUrl: Optional[str] = None
    fixtureFlag: bool = True


class ScoreDimensionResponse(BaseModel):
    dimension: str
    label: str
    rawWeight: float
    normalizedWeight: float
    rawValue: str
    unit: str
    normalizedScore: float
    weightedContribution: float
    reasonText: str


class ExplanationResponse(BaseModel):
    kind: str
    reasonCode: str
    explanation: str


class GraphPosition(BaseModel):
    x: float
    y: float
    z: float = 0.0


class GraphNode(BaseModel):
    id: str
    role: CapabilityRole
    provider: ProviderCode
    serviceId: str
    serviceName: str
    label: str
    region: str
    position: GraphPosition
    attributes: dict[str, Any] = Field(default_factory=dict)


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    label: str
    relationship: str
    protocol: str
    dataClass: str
    crossesProviderBoundary: bool
    egressNote: str = ""


class ArchitectureGraphResponse(BaseModel):
    architectureId: str
    architectureName: str
    providers: list[ProviderCode]
    hybrid: bool
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class ArchitectureCandidateResponse(BaseModel):
    architectureId: str
    projectId: str
    profileId: str
    profileVersion: int
    name: str
    providers: list[ProviderCode]
    hybrid: bool
    feasible: bool
    totalScore: Optional[float] = None
    rankPosition: Optional[int] = None
    estimateStatus: Literal["complete", "incomplete"]
    monthlyCostINR: Optional[float] = None
    monthlyCostMinINR: Optional[float] = None
    monthlyCostMaxINR: Optional[float] = None
    costDisclaimer: str
    costBreakdown: list[CostLineItem] = Field(default_factory=list)
    scoreDimensions: list[ScoreDimensionResponse] = Field(default_factory=list)
    explanations: list[ExplanationResponse] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    sensitivityNotes: list[str] = Field(default_factory=list)
    patternId: Optional[str] = None
    graph: Optional[ArchitectureGraphResponse] = None


class RecommendationSetResponse(BaseModel):
    projectId: str
    profileId: str
    profileVersion: int
    feasibleCount: int
    excludedCount: int
    bestCandidateId: Optional[str] = None
    rankingChanged: Optional[bool] = None
    rankingSummary: str
    disclaimer: str = (
        "Decision-support output, not production-readiness certification. "
        "Ranking is conditional on the selected inputs and weights."
    )
    weightsUsed: ScoringWeights
    feasibleCandidates: list[ArchitectureCandidateResponse]
    excludedCandidates: list[ArchitectureCandidateResponse]


class TerraformGenerateRequest(BaseModel):
    projectSlug: str = Field(
        default="multicloud-demo-api",
        pattern=r"^[a-z][a-z0-9-]{2,32}$",
    )


class ValidationCheckItem(BaseModel):
    checkId: str
    name: str
    status: Literal["passed", "failed", "skipped"]
    detail: str


class ValidationReportResponse(BaseModel):
    reportId: str
    artifactId: str
    result: str
    cliExecuted: bool
    cliStatusMessage: str
    toolVersion: str
    checks: list[ValidationCheckItem]
    notes: list[str]
    createdAt: datetime


class ArtifactResponse(BaseModel):
    artifactId: str
    architectureId: str
    projectId: str
    kind: str
    patternId: str
    supported: bool
    unsupportedReasons: list[str] = Field(default_factory=list)
    files: dict[str, str] = Field(default_factory=dict)
    checksum: str
    banner: str = "Review only — no plan/apply/deployment."
    validationReport: ValidationReportResponse
    createdAt: datetime


class ProjectSummaryResponse(BaseModel):
    projectId: str
    name: str
    description: str
    inputType: str
    status: str
    environmentTag: str
    retentionUntil: datetime
    createdAt: datetime
    updatedAt: datetime
    latestProfileVersion: Optional[int] = None
    latestProfileConfirmed: bool = False
    feasibleCandidateCount: int = 0
    excludedCandidateCount: int = 0


class ProjectDetailResponse(ProjectSummaryResponse):
    latestSource: Optional[SourceSummary] = None
    latestAnalysisRun: Optional[AnalysisRunResponse] = None
    profiles: list[RequirementProfileResponse] = Field(default_factory=list)
    architectures: list[ArchitectureCandidateResponse] = Field(default_factory=list)
