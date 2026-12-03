"use client";

import { Badge, EmptyBlock, Panel } from "@/components/ui";
import { formatConfidence, formatLabel } from "@/lib/format";
import type { Observation, ObservationRole } from "@/types/domain";

const ROLE_TONES: Record<ObservationRole, string> = {
  expected_record: "border-sky-200 bg-sky-50 text-sky-800",
  delivery_record: "border-indigo-200 bg-indigo-50 text-indigo-800",
  physical_observation: "border-emerald-200 bg-emerald-50 text-emerald-800",
};

export function ObservationsTable({ observations }: { observations: Observation[] }) {
  return (
    <Panel
      title="Observations"
      description="Raw extractions with provenance. Documents provide expected/delivery records; photographs provide physical observations."
    >
      {observations.length === 0 ? (
        <EmptyBlock
          title="No observations"
          description="Upload a document or photograph to extract structured attributes."
        />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
                <th className="py-2 pr-3 font-medium">Role</th>
                <th className="py-2 pr-3 font-medium">Source</th>
                <th className="py-2 pr-3 font-medium">Manufacturer</th>
                <th className="py-2 pr-3 font-medium">Model</th>
                <th className="py-2 pr-3 font-medium">Serial</th>
                <th className="py-2 pr-3 font-medium">Qty</th>
                <th className="py-2 pr-3 font-medium">Condition</th>
                <th className="py-2 pr-3 font-medium">Confidence</th>
                <th className="py-2 font-medium">Warnings</th>
              </tr>
            </thead>
            <tbody>
              {observations.map((observation) => (
                <tr key={observation.observation_id} className="border-b border-slate-100">
                  <td className="py-2 pr-3">
                    <Badge tone={ROLE_TONES[observation.observation_role]}>
                      {formatLabel(observation.observation_role)}
                    </Badge>
                  </td>
                  <td className="py-2 pr-3">
                    <p className="text-xs text-slate-700">{formatLabel(observation.source_type)}</p>
                    <p className="font-mono text-[10px] text-slate-400">
                      {observation.source_id}
                    </p>
                  </td>
                  <td className="py-2 pr-3 text-xs text-slate-700">
                    {observation.equipment.manufacturer ?? "—"}
                  </td>
                  <td className="py-2 pr-3 text-xs text-slate-700">
                    {observation.equipment.model_number ?? "—"}
                  </td>
                  <td className="py-2 pr-3 text-xs text-slate-700">
                    {observation.equipment.serial_number ?? "—"}
                  </td>
                  <td className="py-2 pr-3 text-xs text-slate-700">
                    {observation.equipment.quantity ?? "—"}
                  </td>
                  <td className="py-2 pr-3 text-xs text-slate-700">
                    {formatLabel(observation.observed_condition)}
                  </td>
                  <td className="py-2 pr-3 text-xs text-slate-700">
                    {formatConfidence(observation.extraction_confidence)}
                  </td>
                  <td className="py-2 text-xs text-amber-800">
                    {observation.warnings.length > 0 ? (
                      <span title={observation.warnings.join("\n")}>
                        {observation.warnings.length} note(s)
                      </span>
                    ) : (
                      <span className="text-slate-400">—</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}
