import type { CapabilityRole, ProviderCode } from "../types/domain";

export const PROVIDER_META: Record<
  ProviderCode,
  { name: string; short: string; badgeClass: string; colorHex: string; borderHex: string }
> = {
  aws: {
    name: "Amazon Web Services",
    short: "AWS",
    badgeClass: "bg-amber-50 text-amber-800 border-amber-200",
    colorHex: "#D97706",
    borderHex: "#F59E0B",
  },
  azure: {
    name: "Microsoft Azure",
    short: "Azure",
    badgeClass: "bg-sky-50 text-sky-800 border-sky-200",
    colorHex: "#0284C7",
    borderHex: "#38BDF8",
  },
  gcp: {
    name: "Google Cloud",
    short: "GCP",
    badgeClass: "bg-emerald-50 text-emerald-800 border-emerald-200",
    colorHex: "#059669",
    borderHex: "#10B981",
  },
};

export const ROLE_LABELS: Record<CapabilityRole, string> = {
  compute: "Compute / Runtime",
  "relational-database": "Managed Relational DB",
  "object-storage": "Object Storage",
  "networking-ingress": "Networking / Ingress",
  "identity-access": "Identity & Secrets",
  observability: "Observability",
};

export function formatINR(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "Unknown";
  }
  return `₹${Math.round(value).toLocaleString("en-IN")}`;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}
