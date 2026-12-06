import { BookOpen, GraduationCap, Layers, ShieldCheck, Users } from "lucide-react";
import { NoticeBanner, StatusBadge } from "../components/ui";

const TEAM_MEMBERS = [
  {
    name: "Pratham Gupta",
    roll: "2401641520134",
    role: "Team Leader",
    responsibilities: "Requirements, UX, acceptance, integration",
    deliverables: "Requirements, test plan, demo",
    reviews: "Rohit and Saksham",
  },
  {
    name: "Rohit Kumar",
    roll: "2401641520145",
    role: "Frontend & Visualization",
    responsibilities: "React frontend, React Flow 2D, Three.js 3D",
    deliverables: "Architecture Studio",
    reviews: "Raunit (graph)",
  },
  {
    name: "Saksham Omar",
    roll: "2401641520150",
    role: "Backend API & Lifecycle",
    responsibilities: "FastAPI endpoints, schemas, project lifecycle",
    deliverables: "API and OpenAPI documentation",
    reviews: "Ranjeet (imports)",
  },
  {
    name: "Ranjeet Katiyar",
    roll: "2401641520140",
    role: "Imports & Static Analysis",
    responsibilities: "Imports, static analysis, security fixtures",
    deliverables: "Importer, analyzer, fixtures",
    reviews: "Saksham (uploads)",
  },
  {
    name: "Rahul Jaiswal",
    roll: "2401641520137",
    role: "Decision Engine & Pricing",
    responsibilities: "Catalogue, pricing, estimates, constraints, scoring",
    deliverables: "Catalogue, snapshots, scorer",
    reviews: "Pratham (criteria)",
  },
  {
    name: "Raunit Bakshi",
    roll: "2401641520142",
    role: "Persistence, IaC & Testing",
    responsibilities: "Database, Terraform, test automation, release documentation",
    deliverables: "Schema, templates, CI",
    reviews: "Rahul (mappings)",
  },
];

const RESEARCH_THEMES = [
  {
    title: "1. Service Selection & Multi-Criteria Decision Analysis (MCDA)",
    desc: "Reviewed papers explore AHP, TOPSIS, fuzzy logic, and DEA for ranking cloud services. This MVP implements transparent rule-based filtering and editable weighted multi-criteria scoring rather than claiming calibrated or novel ML algorithms.",
  },
  {
    title: "2. Constrained Multi-Cloud Placement",
    desc: "Literature highlights how hard compliance, residency, and latency bounds interact with placement. The engine enforces hard feasibility predicates first and limits candidates to single-cloud or pairwise hybrids (max 2 providers).",
  },
  {
    title: "3. Cost & Performance Modeling",
    desc: "Static source files cannot infer real traffic or live provider billing. All demo estimates expose explicit meters, units, effective dates, and unknown-meter warnings, including modeled cross-provider egress.",
  },
  {
    title: "4. Reliability & Security Governance",
    desc: "Provider component SLAs do not equal end-to-end availability, and multi-cloud topologies introduce additional identity and network boundaries. Unknown security attributes never silently pass mandatory checks.",
  },
  {
    title: "5. Unified Graph Representations",
    desc: "Fragmented workflows separate decision ranking from visual diagrams. One provider-neutral graph model drives both synchronized 2D React Flow and 3D Three.js views plus an accessible node/edge table.",
  },
  {
    title: "6. IaC Generation & Validation",
    desc: "Allows generating review-only Terraform templates strictly from allowlisted patterns and validated inputs, paired with static safety checks and explicit reporting when Terraform CLI validation is absent.",
  },
];

export function ResearchAboutPage() {
  return (
    <div className="space-y-6">
      <section className="panel-surface p-6 space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge tone="cobalt">Project ID: 28_CSAI_4A_14</StatusBadge>
          <StatusBadge tone="neutral">Traditional Narrative Review (25 Papers)</StatusBadge>
          <StatusBadge tone="teal">PSIT Kanpur · CSE (AI)</StatusBadge>
        </div>
        <h1 className="text-xl sm:text-2xl font-bold text-ink">
          Multi-Cloud Decision Engine: An Explainable Cloud Architecture Recommendation and
          Optimization Platform
        </h1>
        <p className="text-sm text-muted leading-relaxed">
          B.Tech Major Project supervised by{" "}
          <strong className="text-ink">Dr. Vipin Kumar Jaiswal</strong> (Associate Professor),
          Department of Computer Science and Engineering (Artificial Intelligence), Pranveer Singh
          Institute of Technology, Kanpur.
        </p>
      </section>

      <NoticeBanner tone="info" title="Academic Scope & Methodology Framing">
        The accompanying literature review is a{" "}
        <strong>traditional narrative review of 25 peer-reviewed journal/conference papers</strong>,
        not a PRISMA/systematic review, meta-analysis, or formal quality appraisal. This platform
        addresses fragmentation across requirements intake, provider/service selection, feasibility
        filtering, cost estimation, graph visualization, and Terraform artifact generation as an{" "}
        <strong>integration and evaluation opportunity</strong> — without claiming algorithmic
        novelty, live pricing accuracy, or measured savings without empirical evaluation evidence.
      </NoticeBanner>

      {/* Six Research Themes */}
      <section className="panel-surface p-6 space-y-4">
        <h2 className="text-base font-semibold text-ink flex items-center gap-2">
          <BookOpen className="h-4 w-4 text-cobalt-600" aria-hidden="true" />
          Literature Synthesis Themes (Fragmentation → Integrated Workflow)
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {RESEARCH_THEMES.map((theme) => (
            <div key={theme.title} className="rounded-control border border-line bg-slate-50/60 p-4 space-y-1.5">
              <h3 className="text-sm font-semibold text-ink">{theme.title}</h3>
              <p className="text-xs text-muted leading-relaxed">{theme.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Proposed Evaluation Plan vs Measured Results */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="panel-surface p-6 space-y-3">
          <h2 className="text-base font-semibold text-ink flex items-center gap-2">
            <Layers className="h-4 w-4 text-cobalt-600" aria-hidden="true" />
            Proposed Evaluation Plan (Targets, Not Measured Claims)
          </h2>
          <ul className="list-disc pl-5 text-xs text-muted space-y-2 leading-relaxed">
            <li>
              <strong>Reproducibility Verification:</strong> Confirm identical confirmed profiles,
              catalogue snapshots, and weights reproduce identical scores and candidate rankings.
            </li>
            <li>
              <strong>Hard-Constraint &amp; Unknown Handling:</strong> Verify disallowed providers,
              unsupported residency, and unknown security attributes trigger explicit exclusions.
            </li>
            <li>
              <strong>Archive &amp; IaC Security Checks:</strong> Test path traversal rejection,
              symlink ignoring, secret redaction, and Terraform template allowlisting.
            </li>
            <li>
              <strong>Responsiveness &amp; Usability Walkthrough:</strong> Measure end-to-end flow on
              named hardware and synthetic test fixtures during faculty evaluation rather than
              reporting unmeasured claims.
            </li>
          </ul>
        </div>

        <div className="panel-surface p-6 space-y-3">
          <h2 className="text-base font-semibold text-ink flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-teal-600" aria-hidden="true" />
            Explicit Non-Goals &amp; System Limitations
          </h2>
          <ul className="list-disc pl-5 text-xs text-muted space-y-2 leading-relaxed">
            <li>Never executes imported user repositories, scripts, package managers, or containers.</li>
            <li>Never deploys infrastructure or runs <code>terraform plan</code> / <code>apply</code>.</li>
            <li>Curated catalogue covers 6 roles across AWS/Azure/GCP; not full cloud parity.</li>
            <li>Pricing fixtures are synthetic offline values (effective 2026-01-15), not live quotes.</li>
            <li>Multi-cloud is recommended only if its score clears the single-cloud margin threshold.</li>
          </ul>
        </div>
      </section>

      {/* Team Table */}
      <section className="panel-surface p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-ink flex items-center gap-2">
            <Users className="h-4 w-4 text-cobalt-600" aria-hidden="true" />
            Project Team &amp; Synopsis Role Allocation (28_CSAI_4A_14)
          </h2>
          <span className="inline-flex items-center gap-1.5 text-xs text-muted">
            <GraduationCap className="h-4 w-4 text-cobalt-600" aria-hidden="true" />
            Supervisor: Dr. Vipin Kumar Jaiswal
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-line text-muted">
                <th className="py-2 pr-3 font-semibold">Member</th>
                <th className="py-2 pr-3 font-semibold">Roll Number</th>
                <th className="py-2 pr-3 font-semibold">Assigned Responsibilities</th>
                <th className="py-2 pr-3 font-semibold">Deliverables</th>
                <th className="py-2 font-semibold">Peer Review</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {TEAM_MEMBERS.map((m, idx) => (
                <tr key={m.roll}>
                  <td className="py-2.5 pr-3 font-semibold text-ink">
                    {idx + 1}. {m.name}
                    {idx === 0 && (
                      <span className="ml-2 text-[10px] font-medium text-cobalt-700 bg-cobalt-50 px-1.5 py-0.5 rounded">
                        Team Leader
                      </span>
                    )}
                  </td>
                  <td className="py-2.5 pr-3 font-mono text-muted">{m.roll}</td>
                  <td className="py-2.5 pr-3 text-ink">{m.responsibilities}</td>
                  <td className="py-2.5 pr-3 text-muted">{m.deliverables}</td>
                  <td className="py-2.5 text-muted">{m.reviews}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-[11px] text-muted">
          Proposed demo presentation handoff order: 1. Pratham, 2. Rohit, 3. Saksham, 4. Ranjeet,
          5. Rahul, 6. Raunit.
        </p>
      </section>
    </div>
  );
}
