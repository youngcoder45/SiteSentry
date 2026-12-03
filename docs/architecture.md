# SiteSentry System Architecture

## Architectural Goals

SiteSentry is designed to be:
1. **Evidence-backed:** Every claim links to an exact source artifact, page, or visual observation.
2. **Deterministic where decisions matter:** AI extracts structured observations; deterministic Python code performs comparisons and discrepancy classification.
3. **Provider-agnostic:** Multimodal model calls sit behind an explicit provider interface (`mock`, `gemini`, etc.) with validation, timeouts, and structured error handling.
4. **Hardware-conscious:** Runs smoothly on CPU-only Linux developer machines (e.g., Intel Core Ultra / 24 GB RAM) with optional cloud multimodal inference.
5. **Incrementally extensible:** Clean layer boundaries allow Phase 1–8 capabilities and future voice/site-tracking modules without rewriting core logic.

---

## Eight Logical Layers

```text
+-------------------------------------------------------------------+
| Layer 1: Frontend (Next.js, TypeScript, Tailwind)                 |
|   Projects | Uploads | Inspection Status | Evidence | Review      |
+-------------------------------------------------------------------+
                 | HTTP / JSON                   ^
                 v                               |
+-----------------------------------+   +---------------------------+
| Layer 2: Backend API (FastAPI)    |   | Layer 8: MCP Server       |
|   Validation, Files, Orchestration|   |   Structured Agent Tools  |
+-----------------------------------+   +---------------------------+
                 |                               |
                 +---------------+---------------+
                                 v
+-------------------------------------------------------------------+
| Shared Business & Intelligence Core (backend/app)                 |
|                                                                   |
|  +-----------------------------+  +----------------------------+  |
|  | Layer 3: Document Intel     |  | Layer 4: Visual Intel      |  |
|  | PDF text, OCR, PO/Challan   |  | Image validation, OCR, VLM |  |
|  +-----------------------------+  +----------------------------+  |
|                 |                                |                |
|                 +---------------+----------------+                |
|                                 v                                 |
|  +-------------------------------------------------------------+  |
|  | Layer 5: Data Normalization (Pydantic v2 Domain Schemas)    |  |
|  +-------------------------------------------------------------+  |
|                                 |                                 |
|                                 v                                 |
|  +-------------------------------------------------------------+  |
|  | Layer 6: Deterministic Reconciliation Engine                |  |
|  | Expected vs. Observed comparison, discrepancy detection     |  |
|  +-------------------------------------------------------------+  |
|                                 |                                 |
|                                 v                                 |
|  +-------------------------------------------------------------+  |
|  | Layer 7: Evidence & Confidence Engine                       |  |
|  | Source provenance, certainty separation, human escalation   |  |
|  +-------------------------------------------------------------+  |
+-------------------------------------------------------------------+
                                 |
                                 v
+-------------------------------------------------------------------+
| Persistence Layer (SQLite via Repository Pattern + File Storage)  |
+-------------------------------------------------------------------+
```

---

## Layer Responsibilities

### Layer 1: Frontend (`frontend/` — Phase 6, implemented)
- Next.js App Router with strict TypeScript and Tailwind CSS; no component library dependency.
- Routes: dashboard (`/`), projects (`/projects`), project detail, new inspection, and the inspection workspace (`/inspections/[id]`).
- The workspace covers the full workflow: evidence uploads with extraction/warning feedback, stored artifacts, observations, findings table, evidence viewer (page numbers, image regions, OCR text, confidence), and human review.
- Every value is rendered from live API responses; there are no hardcoded findings or invented metrics. Loading, error, empty, and duplicate-upload (409) states are explicit.
- Communicates with the backend via a typed API client configured through `NEXT_PUBLIC_API_BASE_URL`.

### Layer 2: Backend API (`backend/app/api/`)
- FastAPI application with Pydantic v2 validation and consistent JSON error envelopes.
- Handles project/inspection lifecycle, file upload validation (MIME type, size limits, safe filenames), and inspection orchestration.
- Workflow endpoints (Phase 5): `POST/GET /api/projects`, `POST/GET /api/inspections`, `/documents`, `/photographs`, `/analyze`, `/report`, `/review`.
- Never exposes internal filesystem paths or secrets to clients (artifact responses carry relative `storage_key` values only).

### Persistence (`backend/app/repositories/` — Phase 5, implemented)
- SQLAlchemy 2 engine from `DATABASE_URL` (SQLite default; PostgreSQL-ready) with a `Database` that owns schema creation and sessions.
- Tables: `projects`, `inspections`, `artifacts`, `observations`, `findings`, `reviews`. Full Pydantic payloads are stored as JSON while indexed columns (project, status, type, certainty) support lookups.
- Files are stored under `STORAGE_DIR` using traversal-safe relative keys.
- Uploading a new artifact invalidates previous findings and returns the inspection to `pending`; analysis sets `processing` before work so interrupted runs are visible; re-analysis replaces findings and clears prior reviews so decisions always apply to a known analysis.

### Layer 3: Document Intelligence (`backend/app/services/documents/` — Phase 2)
- Extracts native PDF text using PyMuPDF and falls back to OCR for scanned pages.
- Parses purchase orders, delivery challans, and equipment specifications.
- Preserves page numbers and raw snippet citations for every extracted attribute.

### Layer 4: Visual Intelligence (`backend/app/services/images/` — Phase 3, implemented)
- Validates uploads (JPEG/PNG/WEBP, decode verification, minimum dimension, size limit) and normalizes them with Pillow: EXIF orientation, downscale for analysis, grayscale + contrast stretch + upscale for OCR. OpenCV is not required; it remains optional for future advanced preprocessing.
- Reads labels with an injectable OCR backend (`TesseractOCRBackend` locally, deterministic fakes in tests) and parses only explicitly printed fields in deterministic Python.
- Sends the normalized image plus OCR text to the AI provider for multimodal extraction, validated against `VisualAnalysisOutput`.
- Enforces epistemic bounds structurally: a vision-model unit count is advisory metadata, and `equipment.quantity` is populated only from distinct readable serial numbers.

**Phase 3 epistemic guarantees**
- An unreadable label yields `null` attributes plus an explicit warning; nothing is inferred.
- When OCR label text and vision output disagree, deterministic OCR text wins and the conflict is recorded in `warnings`.
- Observation quantity is the count of distinct serials read in that photograph, never a claim about the whole delivery; `quantity_is_sufficiently_observable` requires at least two distinct serials.
- Every observation carries at least one `Evidence` row referencing the photograph, with the exact OCR line for each cited field.

### Layer 5: Data Normalization (`backend/app/schemas/`)
- Common typed schemas (`Project`, `Equipment`, `Document`, `Image`, `Inspection`, `Observation`, `Evidence`, `Finding`, `HumanReview`).
- Normalizes vendor names, model strings, units, and uncertainty states without discarding raw extracted values.

### Layer 6: Reconciliation Engine (`backend/app/services/reconciliation/` — Phase 4, implemented)
- Pure Python deterministic comparison rules; no model decides whether two records match.
- Compares expected attributes (from PO/spec) against delivery records (challan) and physical observations (photos/OCR), normalizing case and punctuation before exact comparison.
- Detects quantity discrepancies, model/manufacturer/destination mismatches, conflicting documents, missing expected records or photographs, damaged packaging, and unreadable labels.
- Counts units from **distinct serial numbers** across photographs marked sufficiently observable, so duplicate photos cannot inflate the count; a single-unit close-up yields `insufficient_visual_evidence` instead of a false quantity mismatch.
- Only attributes the documents actually state are reconciled; absent expectations are not treated as discrepancies.

### Layer 7: Evidence & Confidence Engine
- Keeps **extraction confidence** (how clearly an OCR/VLM read a field) separate from **decision certainty** (`verified`, `probable`, `uncertain`, `mismatch`, `missing_evidence`, `conflicting_evidence`).
- Avoids naive score averaging across unrelated fields.
- Flags low-confidence or conflicting findings for human review.

### Layer 8: MCP Server (`mcp/` — Phase 7, planned)
- Will call the same `InspectionWorkflowService` used by the REST API, so status transitions and evidence rules never diverge.
- Built with the official Python MCP SDK, with structured tool inputs and outputs.

---

## AI Provider Abstraction (`backend/app/ai/providers/`)

All multimodal/LLM calls go through `AIProvider`:
- `base.py`: Abstract interface, structured request/response contracts, error types (`ProviderUnavailableError`, `ProviderTimeoutError`, `MalformedOutputError`).
- `mock.py`: Deterministic local provider for offline development and automated tests.
- `gemini.py` (Phases 2–3): Production provider using `GEMINI_API_KEY` with strict timeouts, retry/rate-limit handling, and Pydantic output validation for both document text (`DocumentExtractionOutput`) and photographs (`VisualAnalysisOutput`, sent as inline image data).

Failed extractions raise structured provider errors or return explicit `unknown` states—never silent fallbacks to fabricated findings.
