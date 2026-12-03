"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, ArrowRight, ClipboardPlus } from "lucide-react";

import { AppShell } from "@/components/app-shell";
import {
  EmptyBlock,
  ErrorBlock,
  InspectionStatusBadge,
  LoadingBlock,
  Panel,
} from "@/components/ui";
import { errorMessage, getProject, listInspections } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { Inspection, Project } from "@/types/domain";

export default function ProjectDetailPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const [project, setProject] = useState<Project | null>(null);
  const [inspections, setInspections] = useState<Inspection[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [projectData, inspectionData] = await Promise.all([
        getProject(projectId),
        listInspections(projectId),
      ]);
      setProject(projectData);
      setInspections(inspectionData);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <AppShell>
      <Link
        href="/projects"
        className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-800"
      >
        <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
        All projects
      </Link>

      <div className="mt-3 flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            {project?.name ?? "Project"}
          </h1>
          {project ? (
            <p className="mt-1 text-sm text-slate-600">
              {project.code} · {project.site_location ?? "No site location"} · created{" "}
              {formatDateTime(project.created_at)}
            </p>
          ) : null}
          {project?.description ? (
            <p className="mt-1 max-w-2xl text-sm text-slate-600">{project.description}</p>
          ) : null}
        </div>
        <Link
          href={`/projects/${projectId}/inspections/new`}
          className="inline-flex items-center gap-2 rounded-md bg-[#0f2942] px-3 py-1.5 text-sm font-medium text-white hover:bg-[#17395a]"
        >
          <ClipboardPlus className="h-4 w-4" aria-hidden="true" />
          New inspection
        </Link>
      </div>

      <div className="mt-6 space-y-4">
        {loading ? <LoadingBlock label="Loading project…" /> : null}
        {!loading && error ? <ErrorBlock message={error} onRetry={() => void load()} /> : null}

        {!loading && !error ? (
          <Panel
            title="Inspections"
            description="Delivery verification sessions for this project."
            action={<span className="text-xs text-slate-500">{inspections.length} total</span>}
          >
            {inspections.length === 0 ? (
              <EmptyBlock
                title="No inspections yet"
                description="Start an inspection to upload a purchase order, delivery challan, and site photographs."
                action={
                  <Link
                    href={`/projects/${projectId}/inspections/new`}
                    className="inline-flex items-center gap-1.5 rounded-md bg-[#0f2942] px-3 py-1.5 text-sm font-medium text-white hover:bg-[#17395a]"
                  >
                    Create inspection
                  </Link>
                }
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
                      <th className="py-2 pr-4 font-medium">Inspection</th>
                      <th className="py-2 pr-4 font-medium">Status</th>
                      <th className="py-2 pr-4 font-medium">Findings</th>
                      <th className="py-2 pr-4 font-medium">Evidence</th>
                      <th className="py-2 pr-4 font-medium">Updated</th>
                      <th className="py-2 font-medium" />
                    </tr>
                  </thead>
                  <tbody>
                    {inspections.map((inspection) => {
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
                            {inspection.document_ids.length} doc · {inspection.image_ids.length} photo
                          </td>
                          <td className="py-3 pr-4 text-xs text-slate-500">
                            {formatDateTime(inspection.updated_at)}
                          </td>
                          <td className="py-3 text-right">
                            <Link
                              href={`/inspections/${inspection.inspection_id}`}
                              className="inline-flex items-center gap-1 text-sm font-medium text-sky-700 hover:text-sky-900"
                            >
                              Open
                              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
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
        ) : null}
      </div>
    </AppShell>
  );
}
