# SiteSentry

**Multimodal Construction Site Intelligence & Material Verification Agent**

> Built for **The Dawn of Superintelligence — Kaya AI Grand Challenge (Track 02: Contextual Intelligence, Students Division)**

SiteSentry connects physical construction-site observations with digital project records. Rather than acting as a generic chatbot or CRUD tracker, it extracts structured facts from project documents and site photographs, reconciles them deterministically, cites original evidence for every finding, explicitly surfaces uncertainty, and routes low-confidence or conflicting items for human approval.

## Dashboard

![SiteSentry delivery verification dashboard](public/homepage.png)

---

## The Problem

On large construction projects (such as data centers), material deliveries must match strict procurement and engineering records. Consider a switchgear delivery under Purchase Order `PO-001` (10 units of `SWG-480-A` from Example Electric, destined for Building A, Floor 3). When a shipment arrives, warehouse teams manually cross-check:

- Photographs of delivered equipment and labels
- Purchase orders
- Delivery challans
- Equipment specifications

Common failure modes—missing units (9 arrived instead of 10), model mismatches, unreadable manufacturer labels, damaged packaging, wrong floor allocation, or challan-vs-PO conflicts—are tedious to detect manually and easy to miss.

**SiteSentry automates delivery verification** by producing an evidence-backed inspection report with explicit certainty states and human-in-the-loop review.

---

## Core Engineering Principles

1. **No Hallucinated Information:** Unreadable or missing fields remain `null` or `unknown`—never fabricated.
2. **Evidence-First Architecture:** Every finding references source document/image IDs, page numbers or image regions, extracted text, comparison result, and confidence.
3. **Deterministic Reconciliation:** AI models and OCR extract structured observations; Python performs deterministic comparisons.
4. **Uncertainty Awareness:** Findings distinguish between `verified`, `probable`, `uncertain`, `mismatch`, `missing_evidence`, and `conflicting_evidence`.
5. **Human-in-the-Loop:** Authoritative project records are never mutated without explicit human approval.

---

## Initial Product Workflow (Delivery Verification)

1. User creates a construction project and inspection session.
2. User uploads purchase orders, delivery challans, specifications (PDF/images), and site photographs.
3. Document Intelligence extracts structured expected equipment records with page-level provenance.
4. Visual Intelligence extracts observed labels, quantities, and visible condition with image-region provenance.
5. The Deterministic Reconciliation Engine compares expected vs. observed records.
6. The Evidence & Confidence Engine generates findings and escalates uncertain or mismatched items for human review.

---

## Long-Term Vision

Beyond initial delivery verification, SiteSentry is architected to evolve into a contextual intelligence layer for construction projects:

- **Site & Location Awareness:** Track what is physically present per building/floor/room vs. expected schedules.
- **Voice-Based Site Intelligence:** Transcribe field engineer voice updates (e.g., equipment relocations) and propose verified record updates for human sign-off.
- **Agent Interoperability (MCP):** Expose inspection tools via the Model Context Protocol so external procurement agents (such as Kaya's Amber) can invoke SiteSentry directly.

---

## Architecture Overview

SiteSentry is organized as a modular monorepo:

```text
Sitesentry/
├── backend/        # FastAPI backend, schemas, AI provider abstraction, services
├── frontend/       # Next.js + TypeScript + Tailwind enterprise dashboard
├── mcp/            # Model Context Protocol server (Phase 7)
├── dataset/        # Synthetic construction test scenarios (Phase 8)
├── docs/           # Architecture, roadmap, and data contracts
├── tests/          # Cross-component / end-to-end tests
└── .env.example    # Environment configuration template
```

See [docs/architecture.md](docs/architecture.md) for the 8-layer system design and [docs/data-contracts.md](docs/data-contracts.md) for the Phase 1 entity foundation.

---

## Technology Stack

- **Frontend:** Next.js (App Router), TypeScript, React, Tailwind CSS, Lucide Icons
- **Backend:** Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2 with SQLite (repository-abstracted for PostgreSQL migration)
- **Document & Visual Intelligence (Phases 2–3):** PyMuPDF, Tesseract OCR, Pillow (validation/preprocessing), optional OpenCV for future preprocessing, Pluggable Multimodal AI Provider (`mock` and `gemini`)
- **Agent Interoperability (Phase 7):** Official Python MCP SDK

---

## Development Phases

| Phase | Focus | Status |
| :--- | :--- | :--- |
| **Phase 0** | Repository foundation, architecture docs, starter apps, `/health`, schema base | **Completed** |
| **Phase 1** | Complete Pydantic domain models, validation rules, JSON fixtures | **Completed** |
| **Phase 2** | Document intelligence (PDF text, OCR fallback, PO/challan/spec extraction) | **Completed** |
| **Phase 3** | Visual intelligence (image validation, preprocessing, OCR, multimodal extraction) | **Completed** |
| **Phase 4** | Deterministic reconciliation and contextual findings engine | **Completed** |
| **Phase 5** | Inspection workflow, SQLite persistence, retry/idempotency, human review | **Completed** |
| **Phase 6** | Full enterprise frontend dashboard and evidence viewer | **Completed** |
| **Phase 7** | MCP server integration and external client verification | Planned |
| **Phase 8** | 15+ synthetic scenarios, evaluation metrics, end-to-end prototype | Planned |

See [docs/roadmap.md](docs/roadmap.md) for deliverables and acceptance criteria per phase.

---

## Local Setup

### 1. Configure Environment

```bash
cp .env.example .env
```

By default, `AI_PROVIDER=mock` is configured so the system runs locally without requiring external API keys or a GPU.

The SQLite database and local storage directories are created automatically on the first request.

### 2. Run the Backend

```bash
cd backend
uv venv .venv
source .venv/bin/activate
uv pip install -e ".[dev]"
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Verify health endpoint:

```bash
curl http://127.0.0.1:8000/health
```

### 3. Run the Frontend

```bash
cd frontend
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000) in a browser.

---

## Testing

### Backend Tests

```bash
cd backend
source .venv/bin/activate
pytest
```

### Frontend Checks

```bash
cd frontend
npm run typecheck
npm run lint
npm run build
```

### Frontend Troubleshooting

If `next dev` fails at runtime with an error such as `__webpack_modules__[moduleId] is not a function`, the local `.next` build cache is stale or was produced by a different version of the source (a common result of switching between `next build` and `next dev` with an outdated cache). Reset it and start again:

```bash
cd frontend
npm run clean      # deletes .next
npm run dev
# or, in one step: npm run dev:clean
```

---

## Project Status

**Current Stage:** Phase 6 complete.

Implemented through Phase 6:
- Monorepo layout (`backend/`, `frontend/`, `mcp/`, `dataset/`, `docs/`, `tests/`)
- Architecture, roadmap, and data-contract documentation with canonical JSON example
- FastAPI backend with structured settings, health endpoint (`GET /health`), document extraction endpoint (`POST /api/documents/extract`), and pluggable AI providers (`MockAIProvider` and `GeminiAIProvider`)
- Full Pydantic v2 domain models (`Project`, `Equipment`, `Document`, `Image`, `Inspection`, `Observation`, `Evidence`, `Finding`, `HumanReview`, `InspectionReport`) and matching TypeScript types
- Document intelligence pipeline: PyMuPDF page text extraction, OCR fallback interface (`TesseractOCRBackend`), PO/delivery-challan/specification extraction, and page-level `Evidence` mapping
- Visual intelligence pipeline (`POST /api/images/analyze`): photograph validation, Pillow preprocessing, label OCR, deterministic label parsing, multimodal extraction through `MockAIProvider`/`GeminiAIProvider`, and image `Evidence` with explicit quantity-verification bounds
- Deterministic reconciliation engine (`backend/app/services/reconciliation/`): normalized exact comparisons for model, manufacturer, quantity, and destination; serial-deduplicated unit counts across photographs; purchase-order vs. delivery-challan conflict detection; findings that always carry evidence and escalate any uncertain or mismatched state to human review
- Inspection workflow backed by SQLAlchemy/SQLite (`backend/app/repositories/`): project and inspection endpoints, document/photograph uploads with local file storage, deterministic analysis, stored reports, and human review that drives `needs_review` → `completed`
- Enterprise dashboard (`frontend/`): overview metrics, projects and project detail, inspection creation, document/photograph uploads, findings table, evidence viewer, and human review actions — rendered entirely from live API responses
- Next.js TypeScript frontend starter displaying live backend connectivity status
- Automated tests covering health/config, providers, domain schemas, PDF/OCR ingestion, document extraction, photograph validation/preprocessing, label parsing, visual-analysis bounds, and both extraction APIs

Not yet implemented (scheduled for Phases 7–8):
- MCP server tools and external MCP client verification
- Synthetic 15+ scenario dataset, evaluation metrics, and a reproducible end-to-end demo
