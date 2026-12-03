"use client";

import { FileText, Image as ImageIcon } from "lucide-react";

import { Badge, Panel } from "@/components/ui";
import { formatDateTime, formatLabel } from "@/lib/format";
import type { InspectionDetail } from "@/types/domain";

function formatFileSize(bytes: number): string {
  if (bytes < 1024 * 1024) {
    return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function ArtifactsPanel({ detail }: { detail: InspectionDetail }) {
  return (
    <Panel
      title="Stored artifacts"
      description="Files persisted for this inspection; analyses are reproducible from these uploads."
    >
      <div className="grid gap-6 md:grid-cols-2">
        <div>
          <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            <FileText className="h-4 w-4" aria-hidden="true" />
            Documents ({detail.documents.length})
          </h3>
          {detail.documents.length === 0 ? (
            <p className="mt-2 text-xs text-slate-500">No documents uploaded.</p>
          ) : (
            <ul className="mt-2 space-y-2">
              {detail.documents.map((document) => (
                <li
                  key={document.document_id}
                  className="rounded border border-slate-200 bg-slate-50/60 px-3 py-2"
                >
                  <p className="break-all text-xs font-medium text-slate-800">
                    {document.filename}
                  </p>
                  <div className="mt-1 flex flex-wrap items-center gap-1.5">
                    <Badge>{formatLabel(document.source_type)}</Badge>
                    <Badge>{document.page_count ?? 1} page(s)</Badge>
                    <Badge>{formatFileSize(document.file_size_bytes)}</Badge>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-500">
                    uploaded {formatDateTime(document.uploaded_at)} · {document.parse_status}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div>
          <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            <ImageIcon className="h-4 w-4" aria-hidden="true" />
            Photographs ({detail.images.length})
          </h3>
          {detail.images.length === 0 ? (
            <p className="mt-2 text-xs text-slate-500">No photographs uploaded.</p>
          ) : (
            <ul className="mt-2 space-y-2">
              {detail.images.map((image) => (
                <li
                  key={image.image_id}
                  className="rounded border border-slate-200 bg-slate-50/60 px-3 py-2"
                >
                  <p className="break-all text-xs font-medium text-slate-800">{image.filename}</p>
                  <div className="mt-1 flex flex-wrap items-center gap-1.5">
                    <Badge>
                      {image.width_px ?? "?"}×{image.height_px ?? "?"} px
                    </Badge>
                    <Badge>{formatFileSize(image.file_size_bytes)}</Badge>
                    <Badge>{image.analysis_status}</Badge>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-500">
                    {image.location_hint ?? "No location hint"} · uploaded{" "}
                    {formatDateTime(image.uploaded_at)}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </Panel>
  );
}
