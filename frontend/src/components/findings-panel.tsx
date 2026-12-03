"use client";

import { CertaintyBadge, EmptyBlock, Panel, SeverityBadge } from "@/components/ui";
import { formatLabel } from "@/lib/format";
import type { Finding } from "@/types/domain";

export function FindingsPanel({
  findings,
  selectedId,
  onSelect,
}: {
  findings: Finding[];
  selectedId: string | null;
  onSelect: (findingId: string) => void;
}) {
  const reviewCount = findings.filter((finding) => finding.requires_human_review).length;

  return (
    <Panel
      title="Findings"
      description="Deterministic comparisons only. Select a finding to inspect the evidence behind it."
      action={
        <span className="text-xs text-slate-500">
          {findings.length} finding(s) · {reviewCount} need review
        </span>
      }
    >
      {findings.length === 0 ? (
        <EmptyBlock
          title="No findings yet"
          description="Upload a purchase order and site photographs, then run analysis to produce evidence-backed findings."
        />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
                <th className="py-2 pr-3 font-medium">Type</th>
                <th className="py-2 pr-3 font-medium">Attribute</th>
                <th className="py-2 pr-3 font-medium">Expected</th>
                <th className="py-2 pr-3 font-medium">Observed</th>
                <th className="py-2 pr-3 font-medium">Certainty</th>
                <th className="py-2 pr-3 font-medium">Severity</th>
                <th className="py-2 pr-3 font-medium">Review</th>
                <th className="py-2 font-medium" />
              </tr>
            </thead>
            <tbody>
              {findings.map((finding) => {
                const selected = finding.finding_id === selectedId;
                return (
                  <tr
                    key={finding.finding_id}
                    className={`border-b border-slate-100 align-top ${
                      selected ? "bg-sky-50" : ""
                    }`}
                  >
                    <td className="py-2 pr-3 text-xs font-medium text-slate-800">
                      {formatLabel(finding.finding_type)}
                    </td>
                    <td className="py-2 pr-3 text-xs text-slate-600">
                      {formatLabel(finding.attribute)}
                    </td>
                    <td
                      className="max-w-[11rem] truncate py-2 pr-3 text-xs text-slate-700"
                      title={finding.expected_value ?? undefined}
                    >
                      {finding.expected_value ?? "—"}
                    </td>
                    <td
                      className="max-w-[11rem] truncate py-2 pr-3 text-xs text-slate-700"
                      title={finding.observed_value ?? undefined}
                    >
                      {finding.observed_value ?? "—"}
                    </td>
                    <td className="py-2 pr-3">
                      <CertaintyBadge value={finding.certainty} />
                    </td>
                    <td className="py-2 pr-3">
                      <SeverityBadge value={finding.severity} />
                    </td>
                    <td className="py-2 pr-3 text-xs">
                      {finding.requires_human_review ? (
                        <span className="font-medium text-amber-700">Required</span>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                    <td className="py-2 text-right">
                      <button
                        type="button"
                        onClick={() => onSelect(finding.finding_id)}
                        className="rounded border border-slate-300 px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        {selected ? "Viewing" : "Evidence"}
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}
