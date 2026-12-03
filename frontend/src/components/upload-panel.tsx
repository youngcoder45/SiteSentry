"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import { Camera, FileUp } from "lucide-react";

import { errorMessage, uploadDocument, uploadPhotograph } from "@/lib/api";
import { formatConfidence, formatLabel } from "@/lib/format";
import type { DocumentExtractionResponse, ImageAnalysisResponse } from "@/types/domain";

const DOCUMENT_ROLES = ["purchase_order", "delivery_challan", "specification"] as const;
type DocumentRole = (typeof DOCUMENT_ROLES)[number];

const INPUT_CLASS =
  "mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 file:mr-3 file:rounded file:border-0 file:bg-slate-100 file:px-2 file:py-1 file:text-xs file:font-medium file:text-slate-700 focus:border-sky-500 focus:outline-none focus:ring-1 focus:ring-sky-500";
const LABEL_CLASS = "block text-xs font-medium text-slate-700";
const BUTTON_CLASS =
  "inline-flex w-full items-center justify-center gap-2 rounded-md bg-[#0f2942] px-3 py-2 text-sm font-medium text-white hover:bg-[#17395a] disabled:cursor-not-allowed disabled:opacity-60";

function WarningList({ warnings }: { warnings: string[] }) {
  if (warnings.length === 0) {
    return null;
  }
  return (
    <ul className="mt-2 list-disc space-y-1 pl-4 text-xs leading-relaxed text-amber-800">
      {warnings.map((warning, index) => (
        <li key={`${index}-${warning.slice(0, 24)}`}>{warning}</li>
      ))}
    </ul>
  );
}

export function DocumentUploadForm({
  inspectionId,
  onUploaded,
}: {
  inspectionId: string;
  onUploaded: () => Promise<void> | void;
}) {
  const [role, setRole] = useState<DocumentRole>("purchase_order");
  const [file, setFile] = useState<File | null>(null);
  const [inputKey, setInputKey] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<DocumentExtractionResponse | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) {
      setError("Choose a document file first.");
      return;
    }
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const uploaded = await uploadDocument(inspectionId, file, role);
      setResult(uploaded);
      setFile(null);
      setInputKey((value) => value + 1);
      await onUploaded();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="space-y-3" onSubmit={handleSubmit}>
      <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
        <FileUp className="h-4 w-4" aria-hidden="true" />
        Project document
      </h3>
      <div>
        <label htmlFor="document-role" className={LABEL_CLASS}>
          Document role
        </label>
        <select
          id="document-role"
          value={role}
          onChange={(event) => setRole(event.target.value as DocumentRole)}
          className={INPUT_CLASS}
        >
          {DOCUMENT_ROLES.map((value) => (
            <option key={value} value={value}>
              {formatLabel(value)}
            </option>
          ))}
        </select>
      </div>
      <div>
        <label htmlFor="document-file" className={LABEL_CLASS}>
          File (PDF, PNG, JPEG, or TXT)
        </label>
        <input
          key={inputKey}
          id="document-file"
          type="file"
          accept=".pdf,.png,.jpg,.jpeg,.txt,application/pdf,image/png,image/jpeg,text/plain"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          className={INPUT_CLASS}
        />
      </div>

      {error ? (
        <p role="alert" className="rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
          {error}
        </p>
      ) : null}

      <button type="submit" disabled={busy} className={BUTTON_CLASS}>
        {busy ? "Uploading and extracting…" : "Upload document"}
      </button>

      {result ? (
        <div className="rounded-md border border-emerald-200 bg-emerald-50/70 px-3 py-2 text-xs text-emerald-900">
          <p className="font-medium">
            {result.observations.length} record(s) extracted from {result.document.filename}
          </p>
          {result.observations.map((observation) => (
            <p key={observation.observation_id} className="mt-1 text-emerald-800">
              {observation.equipment.manufacturer ?? "Unknown manufacturer"} ·{" "}
              {observation.equipment.model_number ?? "model unreadable"} · qty{" "}
              {observation.equipment.quantity ?? "—"}
            </p>
          ))}
          <WarningList warnings={result.warnings} />
        </div>
      ) : null}
    </form>
  );
}

export function PhotographUploadForm({
  inspectionId,
  onUploaded,
}: {
  inspectionId: string;
  onUploaded: () => Promise<void> | void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [locationHint, setLocationHint] = useState("");
  const [inputKey, setInputKey] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ImageAnalysisResponse | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) {
      setError("Choose a site photograph first.");
      return;
    }
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const uploaded = await uploadPhotograph(inspectionId, file, locationHint);
      setResult(uploaded);
      setFile(null);
      setInputKey((value) => value + 1);
      await onUploaded();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="space-y-3" onSubmit={handleSubmit}>
      <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
        <Camera className="h-4 w-4" aria-hidden="true" />
        Site photograph
      </h3>
      <div>
        <label htmlFor="photograph-file" className={LABEL_CLASS}>
          File (JPEG, PNG, or WEBP)
        </label>
        <input
          key={inputKey}
          id="photograph-file"
          type="file"
          accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          className={INPUT_CLASS}
        />
      </div>
      <div>
        <label htmlFor="photograph-location" className={LABEL_CLASS}>
          Location hint (optional)
        </label>
        <input
          id="photograph-location"
          value={locationHint}
          onChange={(event) => setLocationHint(event.target.value)}
          maxLength={250}
          placeholder="Loading Bay 2"
          className={INPUT_CLASS}
        />
      </div>

      {error ? (
        <p role="alert" className="rounded border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
          {error}
        </p>
      ) : null}

      <button type="submit" disabled={busy} className={BUTTON_CLASS}>
        {busy ? "Uploading and analyzing…" : "Upload photograph"}
      </button>

      {result ? (
        <div className="rounded-md border border-emerald-200 bg-emerald-50/70 px-3 py-2 text-xs text-emerald-900">
          <p className="font-medium">
            {result.image.filename} · {result.image.width_px}×{result.image.height_px}
          </p>
          <p className="mt-1 text-emerald-800">
            Model {result.observation.equipment.model_number ?? "unreadable"} · qty{" "}
            {result.observation.equipment.quantity ?? "unverified"} · confidence{" "}
            {formatConfidence(result.observation.extraction_confidence)}
          </p>
          {result.label_text ? (
            <p className="mt-1 break-words rounded bg-white/70 px-2 py-1 font-mono text-[11px] text-slate-700">
              {result.label_text.slice(0, 240)}
            </p>
          ) : (
            <p className="mt-1 text-emerald-800">No readable label text in this photograph.</p>
          )}
          <WarningList warnings={result.warnings} />
        </div>
      ) : null}
    </form>
  );
}
