"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, ArrowLeft, RefreshCw, Scale } from "lucide-react";

import { ArtifactsPanel } from "@/components/artifacts-panel";
import { EvidenceViewer } from "@/components/evidence-viewer";
import { FindingsPanel } from "@/components/findings-panel";
import { ObservationsTable } from "@/components/observations-table";
import { ReviewForm } from "@/components/review-form";
import { DocumentUploadForm, PhotographUploadForm } from "@/components/upload-panel";
import {
  EmptyBlock,
  ErrorBlock,
  InspectionStatusBadge,
  LoadingBlock,
  Panel,
  ReviewDecisionBadge,
} from "@/components/ui";
import { analyzeInspection, errorMessage, getInspection } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { HumanReview, InspectionDetail, InspectionStatus } from "@/types/domain";

const STATUS_HINTS: Record<InspectionStatus, string> = {
  created: "Upload a purchase order and site photographs to begin.",
  pending: "Evidence uploaded. Run analysis to reconcile it.",
  processing:
    "Analysis is running, or a previous run was interrupted. Running analysis again is safe and replaces prior findings.",
  needs_review: "Some findings require a human decision before this inspection can complete.",
  completed: "Every finding that required review has a recorded decision.",
  failed: "The last run failed. Fix the cause and run analysis again.",
};

function Metric({
  label,
  value,
  hint,
}: {
  label: string;
  value: string | number;
  hint: string;
}) {
  return (
    <div className="rounded-md border border-slate-200 bg-white px-4 py-3">
      <p className="text-xs uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-1 text-xl font-semibold text-slate-900">{value}</p>
      <p className="mt-0.5 text-[11px] text-slate-500">{hint}</p>
    </div>
  );
}

function ReviewsPanel({ reviews }: { reviews: HumanReview[] }) {
  return (
    <Panel title="Review history" description="Human decisions stored for this inspection.">
      {reviews.length === 0 ? (
        <p className="text-xs text-slate-500">No reviews submitted yet.</p>
      ) : (
        <ul className="space-y-3">
          {reviews.map((review) => (
            <li
              key={review.review_id}
              className="rounded border border-slate-200 bg-slate-50/60 px-3 py-2"
            >
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <ReviewDecisionBadge value={review.decision} />
                <span className="text-slate-600">{review.reviewer_id}</span>
                <span className="ml-auto text-slate-500">
                  {formatDateTime(review.reviewed_at)}
                </span>
              </div>
              {review.rationale ? (
                <p className="mt-2 text-xs text-slate-700">{review.rationale}</p>
              ) : null}
              {review.override_value ? (
                <p className="mt-1 text-xs text-slate-600">
                  Override: {review.override_value}
                </p>
              ) : null}
              <p className="mt-1 font-mono text-[10px] text-slate-400">
                finding {review.finding_id ?? "—"}
              </p>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

export function InspectionWorkspace({ inspectionId }: { inspectionId: string }) {
  const [detail, setDetail] = useState<InspectionDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [selectedFindingId, setSelectedFindingId] = useState<string | null>(null);

  const load = useCallback(
    async (showSpinner = true) => {
      if (showSpinner) {
        setLoading(true);
      }
      setError(null);
      try {
        setDetail(await getInspection(inspectionId));
      } catch (err) {
        setError(errorMessage(err));
      } finally {
        if (showSpinner) {
          setLoading(false);
        }
      }
    },
    [inspectionId],
  );

  useEffect(() => {
    void load();
  }, [load]);

  const inspection = detail?.inspection ?? null;
  const findings = useMemo(() => inspection?.findings ?? [], [inspection]);
  const selectedFinding =
    findings.find((finding) => finding.finding_id === selectedFindingId) ?? null;

  useEffect(() => {
    if (findings.length === 0) {
      if (selectedFindingId !== null) {
        setSelectedFindingId(null);
      }
      return;
    }
    if (!findings.some((finding) => finding.finding_id === selectedFindingId)) {
      const next =
        findings.find((finding) => finding.requires_human_review) ?? findings[0];
      setSelectedFindingId(next.finding_id);
    }
  }, [findings, selectedFindingId]);

  async function handleAnalyze() {
    setAnalyzing(true);
    setError(null);
    setMessage(null);
    try {
      const report = await analyzeInspection(inspectionId);
      setDetail(await getInspection(inspectionId));
      setMessage(
        `Analysis complete — ${report.summary.total_findings} finding(s), ` +
          `${report.summary.human_review_required_count} requiring review.`,
      );
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setAnalyzing(false);
    }
  }

  const reviewRequired = findings.filter((finding) => finding.requires_human_review).length;
  const projectHref = inspection ? `/projects/${inspection.project_id}` : "/projects";

  return (
    <div className="space-y-6">
      <div>
        <Link
          href={projectHref}
          className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-800"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Back to project
        </Link>

        <div className="mt-2 flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
              {inspection?.title ?? "Inspection"}
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              PO {inspection?.purchase_order_ref ?? "—"} · updated{" "}
              {formatDateTime(inspection?.updated_at ?? null)}
            </p>
            {inspection ? (
              <p className="mt-1 text-xs text-slate-500">{STATUS_HINTS[inspection.status]}</p>
            ) : null}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {inspection ? <InspectionStatusBadge value={inspection.status} /> : null}
            <button
              type="button"
              onClick={() => void load(false)}
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
              Refresh
            </button>
            <button
              type="button"
              onClick={() => void handleAnalyze()}
              disabled={analyzing || loading || !inspection}
              className="inline-flex items-center gap-2 rounded-md bg-[#0f2942] px-3 py-1.5 text-sm font-medium text-white hover:bg-[#17395a] disabled:cursor-not-allowed disabled:opacity-60"
            >
              <Scale className="h-4 w-4" aria-hidden="true" />
              {analyzing ? "Analyzing…" : "Run analysis"}
            </button>
          </div>
        </div>
      </div>

      {error ? <ErrorBlock message={error} onRetry={() => void load()} /> : null}

      {message ? (
        <div className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {message}
        </div>
      ) : null}

      {loading && !detail ? <LoadingBlock label="Loading inspection…" /> : null}

      {inspection && detail ? (
        <>
          {inspection.status === "failed" && inspection.error_message ? (
            <div className="flex items-start gap-2 rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              {inspection.error_message}
            </div>
          ) : null}

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Metric
              label="Stored evidence"
              value={`${detail.documents.length} doc · ${detail.images.length} photo`}
              hint="Files persisted for this inspection"
            />
            <Metric
              label="Observations"
              value={inspection.observations.length}
              hint="Document and photograph extractions"
            />
            <Metric
              label="Findings"
              value={findings.length}
              hint={`${detail.summary.mismatch_count} mismatch · ${detail.summary.uncertain_count} uncertain`}
            />
            <Metric
              label="Awaiting review"
              value={reviewRequired}
              hint="Findings without a recorded decision"
            />
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <div className="space-y-6 lg:col-span-2">
              <Panel
                title="Evidence intake"
                description="Uploads are analyzed immediately, persisted, and invalidate prior findings."
              >
                {detail.documents.length === 0 && detail.images.length === 0 ? (
                  <div className="mb-4">
                    <EmptyBlock
                      title="Start with the purchase order"
                      description="Upload the expected record first, then site photographs. Each upload returns structured observations with provenance."
                    />
                  </div>
                ) : null}
                <div className="grid gap-6 md:grid-cols-2">
                  <DocumentUploadForm
                    inspectionId={inspectionId}
                    onUploaded={() => load(false)}
                  />
                  <PhotographUploadForm
                    inspectionId={inspectionId}
                    onUploaded={() => load(false)}
                  />
                </div>
              </Panel>

              <FindingsPanel
                findings={findings}
                selectedId={selectedFindingId}
                onSelect={setSelectedFindingId}
              />

              <ObservationsTable observations={inspection.observations} />

              <ArtifactsPanel detail={detail} />
            </div>

            <div className="space-y-6">
              <EvidenceViewer finding={selectedFinding} />
              {selectedFinding ? (
                <ReviewForm
                  inspectionId={inspectionId}
                  finding={selectedFinding}
                  onReviewed={() => load(false)}
                />
              ) : null}
              <ReviewsPanel reviews={inspection.reviews} />
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
}
