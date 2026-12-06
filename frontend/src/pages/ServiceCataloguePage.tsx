import { useEffect, useState } from "react";
import { Boxes, Search } from "lucide-react";
import { api, ApiError } from "../lib/api";
import { ROLE_LABELS } from "../lib/format";
import { useWorkspace } from "../context/WorkspaceContext";
import { NoticeBanner, PanelSkeleton, ProviderBadge, StatusBadge } from "../components/ui";
import type { CatalogueResponse } from "../types/domain";

export function ServiceCataloguePage() {
  const { pushToast } = useWorkspace();
  const [data, setData] = useState<CatalogueResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [provider, setProvider] = useState("");
  const [role, setRole] = useState("");
  const [region, setRegion] = useState("");
  const [terraformOnly, setTerraformOnly] = useState(false);
  const [search, setSearch] = useState("");

  useEffect(() => {
    setLoading(true);
    void api
      .getCatalogue({
        provider: provider || undefined,
        role: role || undefined,
        region: region || undefined,
        terraform_only: terraformOnly || undefined,
        search: search || undefined,
      })
      .then(setData)
      .catch((err) => {
        const msg = err instanceof ApiError ? err.message : "Could not load service catalogue.";
        pushToast({ tone: "error", title: "Catalogue load error", detail: msg });
      })
      .finally(() => setLoading(false));
  }, [provider, role, region, terraformOnly, search, pushToast]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-ink flex items-center gap-2">
          <Boxes className="h-5 w-5 text-cobalt-600" aria-hidden="true" />
          Curated Cloud Service Catalogue
        </h1>
        <p className="text-sm text-muted">
          Bounded capability-based catalogue across AWS, Microsoft Azure, and Google Cloud with
          illustrative synthetic INR price fixtures.
        </p>
      </div>

      <NoticeBanner tone="info" title="Bounded Curated Catalogue — Not Exhaustive Provider Parity">
        {data?.notice ||
          "This catalogue covers six core capability roles with representative services and synthetic demo price fixtures (effective 2026-01-15)."}
      </NoticeBanner>

      {/* Filters */}
      <section className="panel-surface p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end">
        <div>
          <label htmlFor="cat-search" className="block text-xs font-medium text-ink mb-1">
            Search
          </label>
          <div className="relative">
            <Search className="h-3.5 w-3.5 text-muted absolute left-3 top-2.5" aria-hidden="true" />
            <input
              id="cat-search"
              type="text"
              className="control-input !pl-8"
              placeholder="Service, role, summary..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        </div>

        <div>
          <label htmlFor="cat-provider" className="block text-xs font-medium text-ink mb-1">
            Provider
          </label>
          <select
            id="cat-provider"
            className="control-input"
            value={provider}
            onChange={(e) => setProvider(e.target.value)}
          >
            <option value="">All providers</option>
            <option value="aws">AWS</option>
            <option value="azure">Microsoft Azure</option>
            <option value="gcp">Google Cloud</option>
          </select>
        </div>

        <div>
          <label htmlFor="cat-role" className="block text-xs font-medium text-ink mb-1">
            Capability Role
          </label>
          <select
            id="cat-role"
            className="control-input"
            value={role}
            onChange={(e) => setRole(e.target.value)}
          >
            <option value="">All 6 roles</option>
            {Object.entries(ROLE_LABELS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="cat-region" className="block text-xs font-medium text-ink mb-1">
            Region
          </label>
          <select
            id="cat-region"
            className="control-input"
            value={region}
            onChange={(e) => setRegion(e.target.value)}
          >
            <option value="">All fixture regions</option>
            {(data?.regions || []).map((r) => (
              <option key={r.regionId} value={r.code}>
                {r.code} ({r.displayName})
              </option>
            ))}
          </select>
        </div>

        <label className="inline-flex items-center gap-2 text-xs font-medium text-ink py-2 cursor-pointer">
          <input
            type="checkbox"
            checked={terraformOnly}
            onChange={(e) => setTerraformOnly(e.target.checked)}
          />
          Terraform subset only
        </label>
      </section>

      {loading ? (
        <PanelSkeleton lines={5} />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {(data?.services || []).map((svc) => (
            <article key={svc.serviceId} className="panel-surface p-5 flex flex-col justify-between gap-4">
              <div className="space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <ProviderBadge provider={svc.provider} />
                  <StatusBadge tone={svc.supportedForTerraform ? "teal" : "neutral"}>
                    {svc.supportedForTerraform ? "Terraform Subset" : "Catalogue Only"}
                  </StatusBadge>
                </div>

                <div>
                  <h2 className="text-base font-bold text-ink">{svc.name}</h2>
                  <p className="text-xs font-medium text-cobalt-700">
                    {ROLE_LABELS[svc.role] || svc.role}
                  </p>
                </div>

                <p className="text-xs text-muted leading-relaxed">
                  {String(svc.attributes.summary || "")}
                </p>

                <div className="flex flex-wrap gap-1.5 text-[11px] font-mono">
                  {svc.supportedRegions.map((reg) => (
                    <span key={reg} className="rounded bg-slate-100 px-2 py-0.5 text-ink">
                      {reg}
                    </span>
                  ))}
                  <span className="rounded bg-cobalt-50 px-2 py-0.5 text-cobalt-700">
                    SLA {String(svc.attributes.sla_pct ?? "N/A")}%
                  </span>
                </div>

                {svc.limitations.length > 0 && (
                  <ul className="list-disc pl-4 text-[11px] text-amber-900 space-y-0.5">
                    {svc.limitations.map((lim, idx) => (
                      <li key={idx}>{lim}</li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="border-t border-line pt-3 text-[11px] space-y-1">
                <div className="flex items-center justify-between text-muted">
                  <span className="font-mono">{svc.catalogueVersion}</span>
                  <span>Illustrative demo fixture</span>
                </div>
                {svc.priceFixtures.slice(0, 1).map((pf) => (
                  <p key={pf.priceId} className="font-mono text-ink">
                    {pf.regionCode}: {pf.quantityFormula} ({pf.effectiveDate})
                  </p>
                ))}
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
