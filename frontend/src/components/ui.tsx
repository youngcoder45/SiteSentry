import type { ReactNode } from "react";
import { AlertTriangle, Inbox, Loader2 } from "lucide-react";

import { formatLabel } from "@/lib/format";
import type {
  CertaintyStatus,
  FindingSeverity,
  InspectionStatus,
  ReviewDecision,
} from "@/types/domain";

const CERTAINTY_STYLES: Record<CertaintyStatus, string> = {
  verified: "border-emerald-200 bg-emerald-50 text-emerald-800",
  probable: "border-sky-200 bg-sky-50 text-sky-800",
  uncertain: "border-amber-200 bg-amber-50 text-amber-900",
  mismatch: "border-red-200 bg-red-50 text-red-800",
  missing_evidence: "border-slate-300 bg-slate-100 text-slate-700",
  conflicting_evidence: "border-orange-200 bg-orange-50 text-orange-900",
};

const SEVERITY_STYLES: Record<FindingSeverity, string> = {
  info: "border-slate-200 bg-slate-50 text-slate-600",
  warning: "border-amber-200 bg-amber-50 text-amber-900",
  critical: "border-red-200 bg-red-50 text-red-800",
};

const STATUS_STYLES: Record<InspectionStatus, string> = {
  created: "border-slate-300 bg-slate-100 text-slate-700",
  pending: "border-slate-300 bg-slate-100 text-slate-700",
  processing: "border-sky-200 bg-sky-50 text-sky-800",
  needs_review: "border-amber-200 bg-amber-50 text-amber-900",
  completed: "border-emerald-200 bg-emerald-50 text-emerald-800",
  failed: "border-red-200 bg-red-50 text-red-800",
};

export function Badge({
  children,
  tone = "border-slate-200 bg-slate-50 text-slate-600",
}: {
  children: ReactNode;
  tone?: string;
}) {
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap rounded border px-2 py-0.5 text-xs font-medium ${tone}`}
    >
      {children}
    </span>
  );
}

export function CertaintyBadge({ value }: { value: CertaintyStatus }) {
  return <Badge tone={CERTAINTY_STYLES[value]}>{formatLabel(value)}</Badge>;
}

export function SeverityBadge({ value }: { value: FindingSeverity }) {
  return <Badge tone={SEVERITY_STYLES[value]}>{formatLabel(value)}</Badge>;
}

export function InspectionStatusBadge({ value }: { value: InspectionStatus }) {
  return <Badge tone={STATUS_STYLES[value]}>{formatLabel(value)}</Badge>;
}

const REVIEW_STYLES: Record<ReviewDecision, string> = {
  pending: "border-slate-300 bg-slate-100 text-slate-700",
  approved: "border-emerald-200 bg-emerald-50 text-emerald-800",
  rejected: "border-red-200 bg-red-50 text-red-800",
  needs_followup: "border-amber-200 bg-amber-50 text-amber-900",
};

export function ReviewDecisionBadge({ value }: { value: ReviewDecision }) {
  return <Badge tone={REVIEW_STYLES[value]}>{formatLabel(value)}</Badge>;
}

export function Panel({
  title,
  description,
  action,
  children,
  className = "",
}: {
  title: string;
  description?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section
      className={`rounded-lg border border-slate-200 bg-white shadow-xs ${className}`}
    >
      <header className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 px-5 py-4">
        <div>
          <h2 className="text-sm font-semibold tracking-tight text-slate-900">{title}</h2>
          {description ? (
            <p className="mt-1 text-xs leading-relaxed text-slate-500">{description}</p>
          ) : null}
        </div>
        {action}
      </header>
      <div className="px-5 py-4">{children}</div>
    </section>
  );
}

export function LoadingBlock({ label = "Loading…" }: { label?: string }) {
  return (
    <div
      role="status"
      className="flex items-center gap-2 rounded-md border border-slate-200 bg-white px-4 py-3 text-sm text-slate-600"
    >
      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
      {label}
    </div>
  );
}

export function ErrorBlock({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div className="flex items-start gap-3 rounded-md border border-red-200 bg-red-50 p-4 text-sm text-red-800">
      <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-red-600" aria-hidden="true" />
      <div className="min-w-0">
        <p className="font-medium">Request failed</p>
        <p className="mt-1 break-words text-red-700">{message}</p>
        {onRetry ? (
          <button
            type="button"
            onClick={onRetry}
            className="mt-3 rounded border border-red-300 bg-white px-3 py-1.5 text-xs font-medium text-red-800 hover:bg-red-100"
          >
            Try again
          </button>
        ) : null}
      </div>
    </div>
  );
}

export function EmptyBlock({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-md border border-dashed border-slate-300 bg-slate-50/60 px-4 py-8 text-center">
      <Inbox className="h-6 w-6 text-slate-400" aria-hidden="true" />
      <p className="text-sm font-medium text-slate-700">{title}</p>
      {description ? (
        <p className="max-w-md text-xs leading-relaxed text-slate-500">{description}</p>
      ) : null}
      {action ? <div className="mt-2">{action}</div> : null}
    </div>
  );
}
