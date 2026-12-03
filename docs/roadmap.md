# SiteSentry Development Roadmap

Development is strictly phase-gated across 8 phases. Each phase must produce working code, tests, documentation updates, and an explicit review of limitations before advancing.

---

## Phase 0 — Repository Foundation and Architecture (Completed)
- **Objective:** Establish a clean, runnable monorepo ready for incremental AI and product development.
- **Deliverables:**
  - Monorepo directories (`backend/`, `frontend/`, `mcp/`, `dataset/`, `docs/`, `tests/`)
  - Root `README.md`, `.gitignore`, `.env.example`
  - Architecture, roadmap, and data-contracts docs
  - Runnable FastAPI backend with `GET /health`, settings management, AI provider base/mock interface, and Phase 1 schema foundation
  - Runnable Next.js TypeScript frontend with live backend health check
  - Initial unit tests
- **Acceptance Criteria:** Backend starts, `/health` responds, frontend starts and renders live status, tests pass.

---

## Phase 1 — Data Contracts and Domain Modeling (Completed)
- **Objective:** Finalize Pydantic v2 domain models and JSON serialization contracts.
- **Key Entities:** `Project`, `Equipment`, `Document`, `Image`, `Inspection`, `Observation`, `Evidence`, `Finding`, `HumanReview` (plus `ImageRegion`, `InspectionSummary`, `InspectionReport`).
- **Acceptance Criteria:** Valid records pass, invalid inputs fail with clear errors, canonical JSON example exists (`docs/examples/switchgear_delivery_inspection.json`), unit tests cover all entities and edge cases.

---

## Phase 2 — Document Intelligence (Completed)
- **Objective:** Parse PDFs (native text + scanned OCR fallback) into structured expected records with page-level provenance.
- **Targets:** Purchase Orders, Delivery Challans, Equipment Specifications.
- **Acceptance Criteria:** Uploading a sample PO via `POST /api/documents/extract` returns structured equipment `Observation` records with `Equipment` attributes and `Evidence` page references.

---

## Phase 3 — Visual Intelligence (Completed)
- **Objective:** Process site photographs using validation, preprocessing, OCR, and multimodal extraction behind `AIProvider`.
- **Deliverables:**
  - `backend/app/services/images/preprocessing.py` — Pillow validation (decode, format, minimum dimension, size ceiling), EXIF normalization, analysis downscale, OCR preprocessing, low-resolution warnings
  - `backend/app/services/images/label_parser.py` — deterministic extraction of manufacturer, model, serials, declared quantity, and destination from label OCR text, with per-field snippets
  - `backend/app/services/images/analyzer.py` — merges OCR and vision output, builds `Observation` with image `Evidence`, and applies quantity/conflict guards
  - `ObservedLabel` / `VisualAnalysisOutput` provider contracts; deterministic mock visual path; Gemini `analyze_equipment_image` with inline image data
  - `POST /api/images/analyze` returning the `Image`, `Observation`, preprocessing metadata, label text, and warnings
  - Phase 3 test suite covering validation, preprocessing, label parsing, epistemic bounds, provider conflicts, Gemini output validation, and the API
- **Acceptance Criteria:** Uploading a sample photograph returns structured observations with image evidence references, confidence scores, and explicit `unknown` states when unreadable. A vision-model quantity guess is never promoted to a verified count, and OCR/vision disagreements are surfaced instead of silently resolved.

---

## Phase 4 — Reconciliation and Contextual Intelligence (Completed)
- **Objective:** Deterministic Python comparison between expected records and physical observations.
- **Deliverables:**
  - `backend/app/services/reconciliation/engine.py` — deterministic comparisons (normalized model/manufacturer/destination, integer quantities), serial-deduplicated unit counts, document-conflict detection, condition findings, and `ReconciliationResult` with an `InspectionSummary`
  - `Observation.observed_serial_numbers` added so counting is deduplicated across photographs instead of summed
  - Phase 4 tests including an end-to-end run: PO parsed by Phase 2 + three photographs parsed by Phase 3 → `quantity_mismatch` (10 expected, 9 observed) with page and image evidence
- **Capabilities:** Match verification, quantity mismatch, model/manufacturer mismatch, conflicting documents, insufficient visual evidence, unreadable label escalation, damaged packaging, destination mismatch.
- **Acceptance Criteria:** 10 expected vs. 9 observed generates a quantity discrepancy; an unreadable label produces `uncertain` / human review rather than a fabricated mismatch; duplicate photographs do not double-count units.

---

## Phase 5 — Inspection Workflow and Backend Persistence (Completed)
- **Objective:** End-to-end API endpoints backed by SQLite repositories and safe file storage.
- **Deliverables:**
  - `backend/app/repositories/` — SQLAlchemy 2 engine/session management, ORM tables (`projects`, `inspections`, `artifacts`, `observations`, `findings`, `reviews`), and repositories with JSON payloads validated by the Phase 1 schemas
  - `backend/app/services/storage.py` — traversal-safe local file storage under `STORAGE_DIR`
  - `backend/app/services/inspections.py` — workflow orchestration: uploads, analysis, reports, human review, status derivation, stale-finding invalidation
  - Endpoints: `POST/GET /api/projects`, `GET /api/projects/{id}`, `POST/GET /api/inspections`, `GET /api/inspections/{id}`, `POST /api/inspections/{id}/documents`, `POST /api/inspections/{id}/photographs`, `POST /api/inspections/{id}/analyze`, `GET /api/inspections/{id}/report`, `POST /api/inspections/{id}/review`
  - Phase 5 tests covering CRUD, upload persistence, duplicate rejection, analysis, review resolution, idempotent re-analysis, retry after simulated failure, and restart survival
- **Acceptance Criteria:** Inspections persist across backend restarts; interrupted runs can be identified and retried safely without duplicating findings; an inspection becomes `completed` only when every review-required finding has a non-pending decision.

---

## Phase 6 — Frontend Dashboard (Completed)
- **Objective:** Enterprise construction-tech UI covering projects, uploads, inspection status, findings table, evidence viewer, and human review actions.
- **Deliverables:**
  - Dashboard with real counts (projects, inspections, awaiting review, mismatched findings), recent inspections, and `/health` provider status
  - Projects list with create form (409 duplicate-code handling) and project detail with inspection history
  - New-inspection page that routes straight into the workspace
  - Inspection workspace: document and photograph uploads with extracted/warning feedback, artifact lists, observations table, findings table, evidence viewer (page numbers, image regions, OCR text, confidence), and human review form with rationale enforcement
  - Typed API client (`frontend/src/lib/api.ts`) covering every Phase 5 endpoint, with API error envelopes surfaced in the UI
  - Shared UI primitives for certainty/severity/status/review badges, panels, loading, error, and empty states
  - `GET /api/inspections` now supports a global listing for the dashboard
- **Acceptance Criteria:** The delivery verification workflow can be completed through the UI using live backend responses; no metrics or findings are hardcoded.

---

## Phase 7 — MCP Integration (Next)
- **Objective:** Expose SiteSentry tools (`create_inspection`, `analyze_delivery`, `get_inspection_report`, `get_inspection_evidence`, `submit_human_review`) via the official Python MCP SDK.
- **Acceptance Criteria:** External MCP client executes a full tool workflow and retrieves structured findings with evidence references.

---

## Phase 8 — Testing, Evaluation and First Working Prototype
- **Objective:** Build at least 15 synthetic construction delivery scenarios and evaluate accuracy, false-positive rate, evidence completeness, latency, and estimated cost.
- **Acceptance Criteria:** Reproducible end-to-end demo across UI, REST API, and MCP.
