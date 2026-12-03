"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { ArrowRight, FolderKanban, Plus } from "lucide-react";

import { AppShell } from "@/components/app-shell";
import { EmptyBlock, ErrorBlock, LoadingBlock, Panel } from "@/components/ui";
import { createProject, errorMessage, listProjects } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { Project } from "@/types/domain";

const EMPTY_FORM = { name: "", code: "", siteLocation: "", description: "" };

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setProjects(await listProjects());
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form.name.trim() || !form.code.trim()) {
      setFormError("Project name and code are required.");
      return;
    }
    setSubmitting(true);
    setFormError(null);
    try {
      await createProject({
        name: form.name.trim(),
        code: form.code.trim(),
        site_location: form.siteLocation.trim() || null,
        description: form.description.trim() || null,
      });
      setForm(EMPTY_FORM);
      await load();
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AppShell>
      <div className="mb-6">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Projects</h1>
        <p className="mt-1 text-sm text-slate-600">
          Each project groups inspections for one construction site or delivery scope.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Panel
          title="Create project"
          description="Codes are normalized to uppercase and must be unique."
          className="lg:col-span-1"
        >
          <form className="space-y-4" onSubmit={handleCreate}>
            <div>
              <label htmlFor="project-name" className="block text-xs font-medium text-slate-700">
                Name
              </label>
              <input
                id="project-name"
                value={form.name}
                onChange={(event) => setForm({ ...form, name: event.target.value })}
                required
                maxLength={200}
                placeholder="Data Center Campus A"
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-sky-500 focus:outline-none focus:ring-1 focus:ring-sky-500"
              />
            </div>
            <div>
              <label htmlFor="project-code" className="block text-xs font-medium text-slate-700">
                Code
              </label>
              <input
                id="project-code"
                value={form.code}
                onChange={(event) => setForm({ ...form, code: event.target.value })}
                required
                maxLength={64}
                placeholder="DC-A01"
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm uppercase text-slate-900 placeholder:normal-case placeholder:text-slate-400 focus:border-sky-500 focus:outline-none focus:ring-1 focus:ring-sky-500"
              />
            </div>
            <div>
              <label htmlFor="project-site" className="block text-xs font-medium text-slate-700">
                Site location
              </label>
              <input
                id="project-site"
                value={form.siteLocation}
                onChange={(event) => setForm({ ...form, siteLocation: event.target.value })}
                maxLength={250}
                placeholder="Building A, North Zone"
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-sky-500 focus:outline-none focus:ring-1 focus:ring-sky-500"
              />
            </div>
            <div>
              <label
                htmlFor="project-description"
                className="block text-xs font-medium text-slate-700"
              >
                Description
              </label>
              <textarea
                id="project-description"
                value={form.description}
                onChange={(event) => setForm({ ...form, description: event.target.value })}
                rows={2}
                maxLength={2000}
                placeholder="Switchgear procurement and delivery verification"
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
              className="inline-flex w-full items-center justify-center gap-2 rounded-md bg-[#0f2942] px-3 py-2 text-sm font-medium text-white hover:bg-[#17395a] disabled:cursor-not-allowed disabled:opacity-60"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              {submitting ? "Creating…" : "Create project"}
            </button>
          </form>
        </Panel>

        <div className="space-y-4 lg:col-span-2">
          <Panel
            title="All projects"
            description="Stored project records, newest first."
            action={
              <span className="text-xs text-slate-500">{projects.length} total</span>
            }
          >
            {loading ? <LoadingBlock label="Loading projects…" /> : null}
            {!loading && error ? (
              <ErrorBlock message={error} onRetry={() => void load()} />
            ) : null}
            {!loading && !error && projects.length === 0 ? (
              <EmptyBlock
                title="No projects yet"
                description="Use the form to create your first construction project."
              />
            ) : null}
            {!loading && !error && projects.length > 0 ? (
              <ul className="divide-y divide-slate-100">
                {projects.map((project) => (
                  <li key={project.project_id} className="flex items-start gap-3 py-3">
                    <FolderKanban className="mt-0.5 h-5 w-5 shrink-0 text-slate-400" aria-hidden="true" />
                    <div className="min-w-0 flex-1">
                      <Link
                        href={`/projects/${project.project_id}`}
                        className="text-sm font-medium text-slate-900 hover:text-sky-700"
                      >
                        {project.name}
                      </Link>
                      <p className="mt-0.5 text-xs text-slate-500">
                        {project.code} · {project.site_location ?? "No site location"} · created{" "}
                        {formatDateTime(project.created_at)}
                      </p>
                      {project.description ? (
                        <p className="mt-1 text-xs text-slate-600">{project.description}</p>
                      ) : null}
                    </div>
                    <Link
                      href={`/projects/${project.project_id}`}
                      className="inline-flex items-center gap-1 text-xs font-medium text-sky-700 hover:text-sky-900"
                    >
                      Open
                      <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </Link>
                  </li>
                ))}
              </ul>
            ) : null}
          </Panel>
        </div>
      </div>
    </AppShell>
  );
}
