"use client";

import {
  Badge,
  CertaintyBadge,
  EmptyBlock,
  Panel,
  SeverityBadge,
} from "@/components/ui";
import { formatConfidence, formatLabel, formatRegion } from "@/lib/format";
import type { Finding } from "@/types/domain";

export function EvidenceViewer({ finding }: { finding: Finding | null }) {
  return (
    <Panel
      title="Evidence"
      description="Each finding points at the exact document page, label text, or image region that supports it."
    >
      {!finding ? (
        <EmptyBlock
          title="No finding selected"
          description="Pick a finding row to view its sources, expected and observed values, and confidence."
        />
      ) : (
        <div className="space-y-4">
          <div>
            <p className="text-sm font-medium text-slate-900">{finding.summary}</p>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <CertaintyBadge value={finding.certainty} />
              <SeverityBadge value={finding.severity} />
              <Badge>{formatLabel(finding.finding_type)}</Badge>
              <Badge>confidence {formatConfidence(finding.extraction_confidence)}</Badge>
            </div>
          </div>

          <dl className="grid grid-cols-2 gap-3 text-xs">
            <div>
              <dt className="uppercase tracking-wide text-slate-500">Expected</dt>
              <dd className="mt-0.5 break-words text-slate-800">
                {finding.expected_value ?? "—"}
              </dd>
            </div>
            <div>
              <dt className="uppercase tracking-wide text-slate-500">Observed</dt>
              <dd className="mt-0.5 break-words text-slate-800">
                {finding.observed_value ?? "—"}
              </dd>
            </div>
          </dl>

          {finding.evidence.length === 0 ? (
            <p className="rounded border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
              This finding intentionally has no evidence references. Missing-evidence findings
              record the absence of a required source rather than inventing one.
            </p>
          ) : (
            <ul className="space-y-3">
              {finding.evidence.map((item) => (
                <li
                  key={item.evidence_id}
                  className="rounded-md border border-slate-200 bg-slate-50/60 p-3"
                >
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
                    <Badge tone="border-sky-200 bg-sky-50 text-sky-800">
                      {formatLabel(item.source_type)}
                    </Badge>
                    {item.page_number ? (
                      <span className="text-slate-600">page {item.page_number}</span>
                    ) : null}
                    {item.region ? (
                      <span className="text-slate-600">{formatRegion(item.region)}</span>
                    ) : null}
                    {item.attribute_name ? (
                      <span className="text-slate-500">{formatLabel(item.attribute_name)}</span>
                    ) : null}
                    <span className="ml-auto text-slate-500">
                      confidence {formatConfidence(item.extraction_confidence)}
                    </span>
                  </div>

                  {item.extracted_text ? (
                    <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap break-words rounded border border-slate-200 bg-white p-2 font-mono text-[11px] leading-relaxed text-slate-700">
                      {item.extracted_text}
                    </pre>
                  ) : (
                    <p className="mt-2 text-xs italic text-slate-500">
                      No extracted text recorded for this evidence item.
                    </p>
                  )}

                  {item.notes ? (
                    <p className="mt-2 text-xs text-slate-600">{item.notes}</p>
                  ) : null}
                  <p className="mt-2 font-mono text-[10px] text-slate-400">
                    source {item.source_id}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Panel>
  );
}
