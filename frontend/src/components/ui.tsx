import React from "react";
import { AlertCircle, CheckCircle2, Info, ShieldAlert } from "lucide-react";
import { PROVIDER_META } from "../lib/format";
import type { ProviderCode } from "../types/domain";

export function ProviderBadge({ provider }: { provider: ProviderCode }) {
  const meta = PROVIDER_META[provider];
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-semibold ${meta.badgeClass}`}
    >
      <span
        className="h-1.5 w-1.5 rounded-full"
        style={{ backgroundColor: meta.colorHex }}
        aria-hidden="true"
      />
      {meta.short}
    </span>
  );
}

export function StatusBadge({
  tone,
  children,
}: {
  tone: "neutral" | "cobalt" | "teal" | "amber" | "crimson";
  children: React.ReactNode;
}) {
  const classes: Record<typeof tone, string> = {
    neutral: "bg-slate-100 text-slate-700 border-slate-200",
    cobalt: "bg-cobalt-50 text-cobalt-700 border-cobalt-100",
    teal: "bg-teal-50 text-teal-700 border-teal-200",
    amber: "bg-amber-50 text-amber-700 border-amber-200",
    crimson: "bg-crimson-50 text-crimson-700 border-red-200",
  };
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-0.5 text-xs font-medium ${classes[tone]}`}
    >
      {children}
    </span>
  );
}

export function NoticeBanner({
  tone = "info",
  title,
  children,
  action,
}: {
  tone?: "info" | "warning" | "success" | "danger";
  title?: string;
  children: React.ReactNode;
  action?: React.ReactNode;
}) {
  const styles = {
    info: "bg-cobalt-50/70 border-cobalt-100 text-slate-800",
    warning: "bg-amber-50 border-amber-200 text-amber-950",
    success: "bg-teal-50 border-teal-200 text-teal-950",
    danger: "bg-crimson-50 border-red-200 text-red-950",
  };
  const icons = {
    info: <Info className="h-4 w-4 shrink-0 text-cobalt-600" aria-hidden="true" />,
    warning: <ShieldAlert className="h-4 w-4 shrink-0 text-amber-600" aria-hidden="true" />,
    success: <CheckCircle2 className="h-4 w-4 shrink-0 text-teal-600" aria-hidden="true" />,
    danger: <AlertCircle className="h-4 w-4 shrink-0 text-crimson-600" aria-hidden="true" />,
  };

  return (
    <div
      role="status"
      className={`flex flex-wrap items-start justify-between gap-3 rounded-panel border px-4 py-3 text-sm ${styles[tone]}`}
    >
      <div className="flex items-start gap-2.5 min-w-0 flex-1">
        <div className="mt-0.5">{icons[tone]}</div>
        <div className="min-w-0">
          {title && <p className="font-semibold leading-5">{title}</p>}
          <div className="text-xs sm:text-sm leading-relaxed opacity-90">{children}</div>
        </div>
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}

export function PanelSkeleton({ lines = 3 }: { lines?: number }) {
  return (
    <div className="panel-surface p-5 space-y-3 animate-pulse" aria-busy="true">
      <div className="h-4 w-1/3 rounded bg-slate-200" />
      {Array.from({ length: lines }).map((_, idx) => (
        <div
          key={idx}
          className={`h-3 rounded bg-slate-100 ${idx === lines - 1 ? "w-2/3" : "w-full"}`}
        />
      ))}
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="panel-surface p-8 text-center flex flex-col items-center justify-center gap-3">
      <div className="flex h-11 w-11 items-center justify-center rounded-full bg-slate-100 text-muted">
        {icon}
      </div>
      <h3 className="text-base font-semibold text-ink">{title}</h3>
      <p className="max-w-md text-sm text-muted leading-relaxed">{description}</p>
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}
