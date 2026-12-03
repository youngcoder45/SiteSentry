"use client";

import { useEffect, useState, useCallback } from "react";
import {
  ShieldCheck,
  Server,
  AlertTriangle,
  RefreshCw,
  FileSearch,
  Camera,
  Scale,
  UserCheck,
} from "lucide-react";
import { fetchBackendHealth, getApiBaseUrl } from "@/lib/api";
import type { HealthResponse } from "@/types/domain";

export default function HomePage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const loadHealth = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchBackendHealth();
      setHealth(data);
    } catch (err) {
      setHealth(null);
      setError(err instanceof Error ? err.message : "Unable to reach backend service.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadHealth();
  }, [loadHealth]);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-[#0f2942] text-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-3">
            <ShieldCheck className="h-6 w-6 text-sky-300" />
            <div>
              <h1 className="text-lg font-semibold tracking-tight">SiteSentry</h1>
              <p className="text-xs text-slate-300">
                Construction Site Intelligence &amp; Material Verification
              </p>
            </div>
          </div>
          <span className="rounded border border-slate-500/50 bg-slate-800/70 px-2.5 py-1 text-xs font-medium text-slate-200">
            Phase 0 Foundation
          </span>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-6 py-8">
        <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-xs">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                System Connectivity &amp; Backend Health
              </h2>
              <p className="mt-1 text-sm text-slate-600">
                Live status from{" "}
                <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-800">
                  {getApiBaseUrl()}/health
                </code>
              </p>
            </div>
            <button
              type="button"
              onClick={() => void loadHealth()}
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
              Refresh Status
            </button>
          </div>

          <div className="mt-5">
            {loading && (
              <div className="rounded-md border border-slate-200 bg-slate-50 p-4 text-sm text-slate-600">
                Checking backend service status...
              </div>
            )}

            {!loading && error && (
              <div className="flex items-start gap-3 rounded-md border border-red-200 bg-red-50 p-4 text-sm text-red-800">
                <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-red-600" />
                <div>
                  <p className="font-medium">Backend unreachable</p>
                  <p className="mt-1 text-red-700">{error}</p>
                  <p className="mt-2 text-xs text-red-600">
                    Ensure the FastAPI server is running on {getApiBaseUrl()}.
                  </p>
                </div>
              </div>
            )}

            {!loading && health && (
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-md border border-emerald-200 bg-emerald-50/70 p-4">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium uppercase tracking-wide text-emerald-800">
                      API Status
                    </span>
                    <Server className="h-4 w-4 text-emerald-700" />
                  </div>
                  <p className="mt-2 text-lg font-semibold text-emerald-950 uppercase">
                    {health.status}
                  </p>
                  <p className="mt-1 text-xs text-emerald-800">
                    {health.service} v{health.version}
                  </p>
                </div>

                <div className="rounded-md border border-slate-200 bg-slate-50 p-4">
                  <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
                    Environment
                  </span>
                  <p className="mt-2 text-lg font-semibold text-slate-900">
                    {health.environment}
                  </p>
                  <p className="mt-1 text-xs text-slate-600">
                    Checked {new Date(health.timestamp).toLocaleTimeString()}
                  </p>
                </div>

                <div className="rounded-md border border-slate-200 bg-slate-50 p-4">
                  <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
                    AI Provider
                  </span>
                  <p className="mt-2 text-lg font-semibold text-slate-900">
                    {health.ai_provider.provider_name}
                  </p>
                  <p className="mt-1 text-xs text-slate-600">
                    Mode: {health.ai_provider.mode} (
                    {health.ai_provider.ready ? "ready" : "not ready"})
                  </p>
                </div>

                <div className="rounded-md border border-amber-200 bg-amber-50/70 p-4">
                  <span className="text-xs font-medium uppercase tracking-wide text-amber-800">
                    Workflow Status
                  </span>
                  <p className="mt-2 text-lg font-semibold text-amber-950">
                    Phase 0 Starter
                  </p>
                  <p className="mt-1 text-xs text-amber-800">
                    Inspection endpoints unlock in Phases 1–5
                  </p>
                </div>
              </div>
            )}
          </div>
        </section>

        <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-xs">
          <h2 className="text-base font-semibold text-slate-900">
            Delivery Verification Architecture (Roadmap)
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            Planned workflow modules to reconcile physical site observations against digital records.
          </p>

          <div className="mt-5 grid gap-4 md:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-md border border-slate-200 p-4">
              <FileSearch className="h-5 w-5 text-[#0f2942]" />
              <h3 className="mt-3 text-sm font-semibold text-slate-900">
                1. Document Intelligence
              </h3>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">
                Extract purchase orders, delivery challans, and specifications with page-level provenance (Phase 2).
              </p>
            </div>

            <div className="rounded-md border border-slate-200 p-4">
              <Camera className="h-5 w-5 text-[#0f2942]" />
              <h3 className="mt-3 text-sm font-semibold text-slate-900">
                2. Visual Intelligence
              </h3>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">
                Inspect equipment labels, quantities, and packaging condition from site photos (Phase 3).
              </p>
            </div>

            <div className="rounded-md border border-slate-200 p-4">
              <Scale className="h-5 w-5 text-[#0f2942]" />
              <h3 className="mt-3 text-sm font-semibold text-slate-900">
                3. Deterministic Reconciliation
              </h3>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">
                Compare expected vs. observed attributes in Python without LLM guesswork (Phase 4).
              </p>
            </div>

            <div className="rounded-md border border-slate-200 p-4">
              <UserCheck className="h-5 w-5 text-[#0f2942]" />
              <h3 className="mt-3 text-sm font-semibold text-slate-900">
                4. Evidence &amp; Human Review
              </h3>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">
                Escalate uncertain or mismatched findings for explicit human approval (Phases 5–6).
              </p>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
