"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { ArrowLeft, ClipboardPlus } from "lucide-react";

import { AppShell } from "@/components/app-shell";
import { ErrorBlock, LoadingBlock, Panel } from "@/components/ui";
import { createInspection, errorMessage, getProject } from "@/lib/api";
import type { Project } from "@/types/domain";

export default function NewInspectionPage() {
  const { projectId } = useParams<{ projectId: string }>();
  const router = useRouter();
  const [project, setProject] = useState<Project | null>(null);
  const [title, setTitle] = useState("");
  const [purchaseOrderRef, setPurchaseOrderRef] = useState("");
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    let active = true;
    void (async () => {
      try {
        const data = await getProject(projectId);
        if (active) {
          setProject(data);
          setTitle(`PO delivery verification — ${data.code}`);
        }
      } catch (err) {
        if (active) {
          setLoadError(errorMessage(err));
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    })();
    return () => {
      active = false;
    };
  }, [projectId]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!title.trim()) {
      setFormError("A title is required.");
      return;
    }
    setSubmitting(true);
    setFormError(null);
    try {
      const inspection = await createInspection({
        project_id: projectId,
        title: title.trim(),
        purchase_order_ref: purchaseOrderRef.trim() || null,
      });
      router.push(`/inspections/${inspection.inspection_id}`);
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AppShell>
      <Link
        href={`/projects/${projectId}`}
        className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-800"
      >
        <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
        Back to project
      </Link>

      <div className="mt-3">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          New inspection
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          {project
            ? `${project.name} · ${project.code}`
            : "Create a delivery verification session for this project."}
        </p>
      </div>

      <div className="mt-6 max-w-xl">
        {loading ? <LoadingBlock label="Loading project…" /> : null}
        {!loading && loadError ? (
          <ErrorBlock message={loadError} onRetry={() => router.refresh()} />
        ) : null}

        {!loading && !loadError ? (
          <Panel title="Inspection details" description="You can upload evidence after creating it.">
            <form className="space-y-4" onSubmit={handleSubmit}>
              <div>
                <label htmlFor="inspection-title" className="block text-xs font-medium text-slate-700">
                  Title
                </label>
                <input
                  id="inspection-title"
                  value={title}
                  onChange={(event) => setTitle(event.target.value)}
                  required
                  maxLength={200}
                  className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-sky-500 focus:outline-none focus:ring-1 focus:ring-sky-500"
                />
              </div>
              <div>
                <label htmlFor="inspection-po" className="block text-xs font-medium text-slate-700">
                  Purchase order reference
                </label>
                <input
                  id="inspection-po"
                  value={purchaseOrderRef}
                  onChange={(event) => setPurchaseOrderRef(event.target.value)}
                  maxLength={120}
                  placeholder="PO-001"
                  className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-sky-500 focus:outline-none focus:ring-1 focus:ring-sky-500"
                />
              </div>

              {formError ? (
                <p role="alert" className="rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
                  {formError}
                </p>
              ) : null}

              <button
                type="submit"
                disabled={submitting}
                className="inline-flex items-center gap-2 rounded-md bg-[#0f2942] px-3 py-2 text-sm font-medium text-white hover:bg-[#17395a] disabled:cursor-not-allowed disabled:opacity-60"
              >
                <ClipboardPlus className="h-4 w-4" aria-hidden="true" />
                {submitting ? "Creating…" : "Create inspection"}
              </button>
            </form>
          </Panel>
        ) : null}
      </div>
    </AppShell>
  );
}
