export type ProviderCode = "aws" | "azure" | "gcp";

export type CapabilityRole =
  | "compute"
  | "relational-database"
  | "object-storage"
  | "networking-ingress"
  | "identity-access"
  | "observability";

export type InputType = "sample" | "github" | "zip" | "manual";

export type FindingUserStatus =
  | "needs_confirmation"
  | "confirmed"
  | "edited"
  | "dismissed";

export type AvailabilityTarget = "99.0%" | "99.9%" | "99.95%" | "99.99%";

export interface HealthStatus {
  status: string;
  service: string;
  title: string;
  version: string;
  environment: string;
  serverless: boolean;
  database: {
    configured: boolean;
    connected: boolean;
    dialect: string;
    durable: boolean;
    note: string;
  };
  capabilities: {
    terraformCliAvailable: boolean;
    terraformValidationMode: string;
    directBlobUploadConfigured: boolean;
    maxDirectZipUploadMB: number;
    githubTokenConfigured: boolean;
    cloudDeploymentSupported: boolean;
  };
  disclaimer: string;
}

export interface UploadCapabilities {
  isServerless: boolean;
  vercelPayloadCapMB?: number;
  maxDirectZipMB: number;
  maxSynopsisTargetMB: number;
  maxExpandedMB: number;
  maxFiles: number;
  maxInspectedFileBytes: number;
  directBlobUploadEnabled: boolean;
  blobAccessMode?: "private" | "public";
  message: string;
}

export interface AuthUser {
  userId: string;
  email: string;
  name: string;
  isDemo: boolean;
}

export interface AuthSession {
  accessToken: string;
  tokenType: "Bearer";
  expiresAt: string;
  sessionKind: "user" | "demo";
  user: AuthUser;
}

export interface AuthMe extends AuthUser {
  sessionKind: "user" | "demo";
  expiresAt: string;
}

export interface BlobUploadInit {
  uploadId: string;
  pathname: string;
  blobAccessMode: "private" | "public";
  maxArchiveBytes: number;
  expiresAt: string;
}

export interface UploadProgressInfo {
  loaded: number;
  total: number;
  percentage: number;
}

export interface FileInventoryEntry {
  path: string;
  sizeBytes: number;
  status: "inspected" | "ignored" | "rejected";
  reason: string;
}

export interface SafetyCheckResult {
  check: string;
  passed: boolean;
  detail: string;
}

export interface SourceSummary {
  sourceId: string;
  projectId: string;
  kind: string;
  repoRef?: string | null;
  archiveHash?: string | null;
  byteSize: number;
  fileCount: number;
  status: string;
  inventory: FileInventoryEntry[];
  safetyChecks: SafetyCheckResult[];
  createdAt: string;
}

export interface Finding {
  findingId: string;
  componentId: string;
  componentName: string;
  capability: CapabilityRole;
  label: string;
  evidencePath: string;
  evidenceExcerptSanitized: string;
  confidence: number;
  ruleId: string;
  analyzerVersion: string;
  userStatus: FindingUserStatus;
  warning: string;
  editedNotes?: string | null;
}

export interface AnalysisRun {
  runId: string;
  projectId: string;
  sourceId?: string | null;
  analyzerVersion: string;
  status: string;
  notice: string;
  summary: Record<string, unknown>;
  findings: Finding[];
  source?: SourceSummary | null;
  createdAt: string;
}

export interface WorkloadSpec {
  peakRequestsPerSecond: number;
  storageGB: number;
  monthlyEgressGB: number;
  preferredCountry: "IN" | "US" | "ANY";
  preferredRegionLabel: string;
  monthlyBudgetINR: number;
  budgetIsHardConstraint: boolean;
  availabilityPreference: AvailabilityTarget;
  availabilityMode: "preference" | "hard_requirement";
  maxProviders: number;
  allowedProviders: ProviderCode[];
  hybridMarginThreshold: number;
  security: string[];
  requiredCapabilities: CapabilityRole[];
}

export interface ScoringWeights {
  cost: number;
  capabilityFit: number;
  reliability: number;
  securityAlignment: number;
  regionalPerformanceFit: number;
  operationalSimplicity: number;
}

export interface RequirementProfile {
  profileId: string;
  projectId: string;
  version: number;
  isConfirmed: boolean;
  confirmedAt?: string | null;
  workload: WorkloadSpec;
  weights: ScoringWeights;
  weightsDisclaimer: string;
  sourcesMap: Record<string, string>;
  notes: string;
  createdAt: string;
}

export interface CostLineItem {
  meter: string;
  serviceName: string;
  provider: ProviderCode;
  region: string;
  unit: string;
  quantityAssumption: string;
  unitPriceINR?: number | null;
  monthlyINR?: number | null;
  status: "modeled" | "unknown";
  effectiveDate: string;
  sourceUrl?: string | null;
  fixtureFlag: boolean;
}

export interface ScoreDimension {
  dimension: string;
  label: string;
  rawWeight: number;
  normalizedWeight: number;
  rawValue: string;
  unit: string;
  normalizedScore: number;
  weightedContribution: number;
  reasonText: string;
}

export interface ExplanationItem {
  kind: string;
  reasonCode: string;
  explanation: string;
}

export interface GraphNode {
  id: string;
  role: CapabilityRole;
  provider: ProviderCode;
  serviceId: string;
  serviceName: string;
  label: string;
  region: string;
  position: { x: number; y: number; z: number };
  attributes: Record<string, unknown>;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  label: string;
  relationship: string;
  protocol: string;
  dataClass: string;
  crossesProviderBoundary: boolean;
  egressNote: string;
}

export interface ArchitectureGraph {
  architectureId: string;
  architectureName: string;
  providers: ProviderCode[];
  hybrid: boolean;
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface ArchitectureCandidate {
  architectureId: string;
  projectId: string;
  profileId: string;
  profileVersion: number;
  name: string;
  providers: ProviderCode[];
  hybrid: boolean;
  feasible: boolean;
  totalScore?: number | null;
  rankPosition?: number | null;
  estimateStatus: "complete" | "incomplete";
  monthlyCostINR?: number | null;
  monthlyCostMinINR?: number | null;
  monthlyCostMaxINR?: number | null;
  costDisclaimer: string;
  costBreakdown: CostLineItem[];
  scoreDimensions: ScoreDimension[];
  explanations: ExplanationItem[];
  warnings: string[];
  assumptions: string[];
  sensitivityNotes: string[];
  patternId?: string | null;
  graph?: ArchitectureGraph | null;
}

export interface RecommendationSet {
  projectId: string;
  profileId: string;
  profileVersion: number;
  feasibleCount: number;
  excludedCount: number;
  bestCandidateId?: string | null;
  rankingChanged?: boolean | null;
  rankingSummary: string;
  disclaimer: string;
  weightsUsed: ScoringWeights;
  feasibleCandidates: ArchitectureCandidate[];
  excludedCandidates: ArchitectureCandidate[];
}

export interface ValidationCheckItem {
  checkId: string;
  name: string;
  status: "passed" | "failed" | "skipped";
  detail: string;
}

export interface ValidationReport {
  reportId: string;
  artifactId: string;
  result: string;
  cliExecuted: boolean;
  cliStatusMessage: string;
  toolVersion: string;
  checks: ValidationCheckItem[];
  notes: string[];
  createdAt: string;
}

export interface ArtifactBundle {
  artifactId: string;
  architectureId: string;
  projectId: string;
  kind: string;
  patternId: string;
  supported: boolean;
  unsupportedReasons: string[];
  files: Record<string, string>;
  checksum: string;
  banner: string;
  validationReport: ValidationReport;
  createdAt: string;
}

export interface ProjectSummary {
  projectId: string;
  name: string;
  description: string;
  inputType: string;
  status: string;
  environmentTag: string;
  retentionUntil: string;
  createdAt: string;
  updatedAt: string;
  latestProfileVersion?: number | null;
  latestProfileConfirmed: boolean;
  feasibleCandidateCount: number;
  excludedCandidateCount: number;
}

export interface ProjectDetail extends ProjectSummary {
  latestSource?: SourceSummary | null;
  latestAnalysisRun?: AnalysisRun | null;
  profiles: RequirementProfile[];
  architectures: ArchitectureCandidate[];
}

export interface ImportJob {
  jobId: string;
  projectId: string;
  status: string;
  source: SourceSummary;
  analysisRun: AnalysisRun;
}

export interface CatalogueService {
  serviceId: string;
  provider: ProviderCode;
  providerName: string;
  role: CapabilityRole;
  name: string;
  supportedRegions: string[];
  supportedForTerraform: boolean;
  catalogueVersion: string;
  attributes: Record<string, unknown>;
  limitations: string[];
  priceFixtures: Array<{
    priceId: string;
    regionCode: string;
    skuMeter: string;
    unit: string;
    quantityFormula: string;
    unitPrice?: number | null;
    currency: string;
    effectiveDate: string;
    sourceUrl?: string | null;
    adapterVersion: string;
    fixtureFlag: boolean;
  }>;
}

export interface CatalogueResponse {
  catalogueVersion: string;
  fixtureOnly: boolean;
  notice: string;
  priceDisclaimer: string;
  providers: Array<{
    providerId: string;
    code: ProviderCode;
    name: string;
    geography: string;
  }>;
  regions: Array<{
    regionId: string;
    provider: ProviderCode;
    code: string;
    displayName: string;
    geography: string;
    isIndiaRegion: boolean;
  }>;
  services: CatalogueService[];
}
