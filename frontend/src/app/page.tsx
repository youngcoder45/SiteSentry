"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  ClipboardCheck,
  FolderKanban,
  RefreshCw,
  Scale,
  ShieldAlert,
  XCircle,
} from "lucide-react";

import { AppShell } from "@/components/app-shell";
import {
  EmptyBlock,
  ErrorBlock,
  InspectionStatusBadge,
  LoadingBlock,
  Panel,
} from "@/components/ui";
import {
  errorMessage,
  fetchBackendHealth,
  listInspections,
  listProjects,
} from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { HealthResponse, Inspection, Project } from "@/types/domain";

function MetricCard({
  label,
  value,
  detail,
  icon,
  tone,
}: {
  label: string;
  value: number;
  detail: string;
  icon: React.ReactNode;
  tone: string;
}) {
  return (
    <div className={`rounded-lg border p-4 ${tone}`}>
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium uppercase tracking-wide">{label}</span>
        {icon}
      </div>
      <p className="mt-2 text-2xl font-semibold">{value}</p>
      <p className="mt-1 text-xs opacity-80">{detail}</p>
    </div>
  );
}

export default function DashboardPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [inspections, setInspections] = useState<Inspection[]>([]);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [projectData, inspectionData, healthData] = await Promise.all([
        listProjects(),
        listInspections(),
        fetchBackendHealth(),
      ]);
      setProjects(projectData);
      setInspections(inspectionData);
      setHealth(healthData);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const projectNames = new Map(projects.map((project) => [project.project_id, project.name]));
  const needingReview = inspections.filter(
    (inspection) => inspection.status === "needs_review",
  ).length;
  const completed = inspections.filter(
    (inspection) => inspection.status === "completed",
  ).length;
  const mismatchFindings = inspections
    .flatMap((inspection) => inspection.findings)
    .filter((finding) => finding.certainty === "mismatch").length;
  const recent = [...inspections]
    .sort((left, right) => right.updated_at.localeCompare(left.updated_at))
    .slice(0, 6);

  return (
    <AppShell>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Delivery verification dashboard
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Live state from the SiteSentry API — every number below reflects stored inspections.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void load()}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
            Refresh
          </button>
          <Link
            href="/projects"
            className="inline-flex items-center gap-1.5 rounded-md bg-[#0f2942] px-3 py-1.5 text-sm font-medium text-white hover:bg-[#17395a]"
          >
            Manage projects
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
      </div>

      {loading ? <LoadingBlock label="Loading projects and inspections…" /> : null}
      {!loading && error ? <ErrorBlock message={error} onRetry={() => void load()} /> : null}

      {!loading && !error ? (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              label="Projects"
              value={projects.length}
              detail="Active project containers"
              icon={<FolderKanban className="h-4 w-4" aria-hidden="true" />}
              tone="border-slate-200 bg-white text-slate-900"
            />
            <MetricCard
              label="Inspections"
              value={inspections.length}
              detail="Delivery verification sessions"
              icon={<ClipboardCheck className="h-4 w-4" aria-hidden="true" />}
              tone="border-slate-200 bg-white text-slate-900"
            />
            <MetricCard
              label="Awaiting review"
              value={needingReview}
              detail="Findings needing a human decision"
              icon={<ShieldAlert className="h-4 w-4" aria-hidden="true" />}
              tone="border-amber-200 bg-amber-50 text-amber-900"
            />
            <MetricCard
              label="Mismatched findings"
              value={mismatchFindings}
              detail={`${completed} inspection(s) completed`}
              icon={<Scale className="h-4 w-4" aria-hidden="true" />}
              tone="border-red-200 bg-red-50 text-red-900"
            />
          </div>

          <Panel
            title="Recent inspections"
            description="Ordered by last update. Findings and statuses are read back from storage."
          >
            {recent.length === 0 ? (
              <EmptyBlock
                title="No inspections yet"
                description="Create a project, then start an inspection to upload a purchase order and site photographs."
                action={
                  <Link
                    href="/projects"
                    className="inline-flex items-center gap-1.5 rounded-md bg-[#0f2942] px-3 py-1.5 text-sm font-medium text-white hover:bg-[#17395a]"
                  >
                    Create a project
                  </Link>
                }
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
                      <th className="py-2 pr-4 font-medium">Inspection</th>
                      <th className="py-2 pr-4 font-medium">Project</th>
                      <th className="py-2 pr-4 font-medium">Status</th>
                      <th className="py-2 pr-4 font-medium">Findings</th>
                      <th className="py-2 pr-4 font-medium">Updated</th>
                      <th className="py-2 font-medium" />
                    </tr>
                  </thead>
                  <tbody>
                    {recent.map((inspection) => {
                      const reviewRequired = inspection.findings.filter(
                        (finding) => finding.requires_human_review,
                      ).length;
                      return (
                        <tr key={inspection.inspection_id} className="border-b border-slate-100">
                          <td className="py-3 pr-4">
                            <p className="font-medium text-slate-900">{inspection.title}</p>
                            <p className="text-xs text-slate-500">
                              PO {inspection.purchase_order_ref ?? "—"}
                            </p>
                          </td>
                          <td className="py-3 pr-4 text-slate-700">
                            {projectNames.get(inspection.project_id) ?? inspection.project_id}
                          </td>
                          <td className="py-3 pr-4">
                            <InspectionStatusBadge value={inspection.status} />
                          </td>
                          <td className="py-3 pr-4 text-slate-700">
                            {inspection.findings.length}
                            {reviewRequired > 0 ? (
                              <span className="ml-1 text-xs text-amber-700">
                                ({reviewRequired} review)
                              </span>
                            ) : null}
                          </td>
                          <td className="py-3 pr-4 text-xs text-slate-500">
                            {formatDateTime(inspection.updated_at)}
                          </td>
                          <td className="py-3 text-right">
                            <Link
                              href={`/inspections/${inspection.inspection_id}`}
                              className="text-sm font-medium text-sky-700 hover:text-sky-900"
                            >
                              Open
                            </Link>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          <Panel
            title="System status"
            description="Reported by GET /health on the backend."
          >
            {health ? (
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                  <p className="text-xs uppercase tracking-wide text-slate-500">Environment</p>
                  <p className="mt-1 text-sm font-medium text-slate-900">{health.environment}</p>
                  <p className="mt-0.5 text-xs text-slate-500">
                    {health.service} v{health.version}
                  </p>
                </div>
                <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                  <p className="text-xs uppercase tracking-wide text-slate-500">AI provider</p>
                  <p className="mt-1 text-sm font-medium text-slate-900">
                    {health.ai_provider.provider_name}
                  </p>
                  <p className="mt-0.5 text-xs text-slate-500">{health.ai_provider.mode}</p>
                </div>
                <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                  <p className="text-xs uppercase tracking-wide text-slate-500">Provider ready</p>
                  <p className="mt-1 flex items-center gap-1.5 text-sm font-medium text-slate-900">
                    {health.ai_provider.ready ? (
                      <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" />
                    ) : (
                      <XCircle className="h-4 w-4 text-red-600" aria-hidden="true" />
                    )}
                    {health.ai_provider.ready ? "Yes" : "No"}
                  </p>
                  <p className="mt-0.5 text-xs text-slate-500">
                    {health.ai_provider.detail ?? "No detail reported"}
                  </p>
                </div>
                <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                  <p className="text-xs uppercase tracking-wide text-slate-500">Last health check</p>
                  <p className="mt-1 text-sm font-medium text-slate-900">
                    {formatDateTime(health.timestamp)}
                  </p>
                  <p className="mt-0.5 text-xs text-slate-500">Status: {health.status}</p>
                </div>
              </div>
            ) : (
              <EmptyBlock title="Health data unavailable" />
            )}
          </Panel>
        </div>
      ) : null}
    </AppShell>
  );
}
