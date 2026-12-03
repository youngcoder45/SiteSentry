"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import { CheckCircle2, UserCheck } from "lucide-react";

import { Panel } from "@/components/ui";
import { errorMessage, submitReview } from "@/lib/api";
import { formatLabel } from "@/lib/format";
import type { Finding, ReviewDecision } from "@/types/domain";

const DECISIONS: ReviewDecision[] = ["approved", "rejected", "needs_followup"];

const INPUT_CLASS =
  "mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-sky-500 focus:outline-none focus:ring-1 focus:ring-sky-500";

export function ReviewForm({
  inspectionId,
  finding,
  onReviewed,
}: {
  inspectionId: string;
  finding: Finding;
  onReviewed: () => Promise<void> | void;
}) {
  const [reviewerId, setReviewerId] = useState("");
  const [decision, setDecision] = useState<ReviewDecision>("approved");
  const [rationale, setRationale] = useState("");
  const [overrideValue, setOverrideValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  if (!finding.requires_human_review) {
    return (
      <Panel title="Human review">
        <p className="text-xs leading-relaxed text-slate-600">
          This finding does not require human review. Verified exact matches are recorded
          automatically; only uncertain, mismatched, conflicting, or missing-evidence findings need
          a decision.
        </p>
      </Panel>
    );
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!reviewerId.trim()) {
      setError("Reviewer ID is required.");
      return;
    }
    if ((decision === "rejected" || decision === "needs_followup") && !rationale.trim()) {
      setError("A rationale is required for rejected or needs_followup decisions.");
      return;
    }
    setBusy(true);
    setError(null);
    setSuccess(false);
    try {
      await submitReview(inspectionId, {
        finding_id: finding.finding_id,
        reviewer_id: reviewerId.trim(),
        decision,
        rationale: rationale.trim() || null,
        override_value: overrideValue.trim() || null,
      });
      setSuccess(true);
      setRationale("");
      setOverrideValue("");
      await onReviewed();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel
      title="Human review"
      description="Decisions are stored against this finding and drive the inspection status."
    >
      <form className="space-y-3" onSubmit={handleSubmit}>
        <div>
          <label htmlFor="reviewer-id" className="block text-xs font-medium text-slate-700">
            Reviewer ID
          </label>
          <input
            id="reviewer-id"
            value={reviewerId}
            onChange={(event) => setReviewerId(event.target.value)}
            required
            maxLength={64}
            placeholder="eng_wh_01"
            className={INPUT_CLASS}
          />
        </div>

        <div>
          <label htmlFor="review-decision" className="block text-xs font-medium text-slate-700">
            Decision
          </label>
          <select
            id="review-decision"
            value={decision}
            onChange={(event) => setDecision(event.target.value as ReviewDecision)}
            className={INPUT_CLASS}
          >
            {DECISIONS.map((value) => (
              <option key={value} value={value}>
                {formatLabel(value)}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="review-rationale" className="block text-xs font-medium text-slate-700">
            Rationale {decision === "approved" ? "(optional)" : "(required)"}
          </label>
          <textarea
            id="review-rationale"
            value={rationale}
            onChange={(event) => setRationale(event.target.value)}
            rows={3}
            maxLength={2000}
            placeholder="Recount confirmed nine units in the staging bay."
            className={INPUT_CLASS}
          />
        </div>

        <div>
          <label htmlFor="review-override" className="block text-xs font-medium text-slate-700">
            Override value (optional)
          </label>
          <input
            id="review-override"
            value={overrideValue}
            onChange={(event) => setOverrideValue(event.target.value)}
            maxLength={500}
            placeholder="9"
            className={INPUT_CLASS}
          />
        </div>

        {error ? (
          <p role="alert" className="rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
            {error}
          </p>
        ) : null}

        {success ? (
          <p className="flex items-center gap-1.5 rounded border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
            Review recorded.
          </p>
        ) : null}

        <button
          type="submit"
          disabled={busy}
          className="inline-flex w-full items-center justify-center gap-2 rounded-md bg-[#0f2942] px-3 py-2 text-sm font-medium text-white hover:bg-[#17395a] disabled:cursor-not-allowed disabled:opacity-60"
        >
          <UserCheck className="h-4 w-4" aria-hidden="true" />
          {busy ? "Submitting…" : "Submit review"}
        </button>
      </form>
    </Panel>
  );
}
