# SiteSentry Data Contracts (Phase 1)

This document defines the canonical domain entities implemented in **Phase 1**.

- Python source of truth: [`backend/app/schemas/base.py`](../backend/app/schemas/base.py) and [`backend/app/schemas/domain.py`](../backend/app/schemas/domain.py)
- TypeScript mirror: [`frontend/src/types/domain.ts`](../frontend/src/types/domain.ts)
- Canonical JSON example: [`docs/examples/switchgear_delivery_inspection.json`](examples/switchgear_delivery_inspection.json)

---

## Design Rules

1. **Explicit Provenance:** Every `Observation` requires at least one `Evidence` anchor matching its `source_id` and `source_type`. Every `Finding` (except `missing_evidence`) requires at least one `Evidence` record.
2. **Epistemic Honesty:** Unobserved attributes default to `None` (`null` in JSON) or `unknown`—never fabricated.
3. **Separation of Confidence and Certainty:**
   - `extraction_confidence` (`0.0` to `1.0`, or `None`): How clearly an OCR/parser/model extracted an attribute.
   - `certainty` (`CertaintyStatus`): Deterministic reconciliation state (`verified`, `probable`, `uncertain`, `mismatch`, `missing_evidence`, `conflicting_evidence`).
4. **Mandatory Escalation Invariant:** Findings with `uncertain`, `mismatch`, `missing_evidence`, or `conflicting_evidence` certainty—or `critical` severity—must set `requires_human_review=True`.
5. **Security & Path Safety:** Uploaded `Document` and `Image` filenames reject path traversal (`..`, `/`, `\`), `sha256` digests are validated as 64-char hex strings, and internal `storage_key` fields forbid absolute paths.

---

## Core Entities

| Entity | ID Prefix | Responsibility |
| :--- | :--- | :--- |
| `Project` | `proj_` | Construction site metadata (`name`, `code`, `site_location`, `status`, timestamps) |
| `Equipment` | `eq_` | Normalized equipment spec (`manufacturer`, `model_number`, `serial_number`, `quantity`, `unit`, `destination`, `purchase_order_ref`, `expected_delivery_date`) |
| `Document` | `doc_` | Uploaded project document (`purchase_order`, `delivery_challan`, `specification`) with `sha256`, `page_count`, and `parse_status` |
| `Image` | `img_` | Uploaded site photograph (`photograph`) with dimensions, `location_hint`, `sha256`, and `analysis_status` |
| `Evidence` | `ev_` | Traceable anchor (`source_id`, `source_type`, optional `page_number` for docs, optional normalized `ImageRegion` bounding box, `extracted_text`) |
| `Observation` | `obs_` | Single-source extraction tied to `observation_role`, `equipment`, `observed_condition`, `observed_serial_numbers` (all distinct serials read), `quantity_is_sufficiently_observable`, `field_confidences`, and `evidence` |
| `Finding` | `fnd_` | Deterministic comparison result (`finding_type`, `attribute`, `expected_value`, `observed_value`, `certainty`, `severity`, `requires_human_review`, `evidence`) |
| `HumanReview` | `rev_` | Reviewer sign-off (`decision`, `reviewer_id`, `rationale`, `override_value`); rejects `rejected`/`needs_followup` without a `rationale` |
| `Inspection` | `insp_` | Verification session tying `project_id`, `document_ids`, `image_ids`, `observations`, `findings`, and `reviews` |
| `InspectionSummary` / `InspectionReport` | — | Deterministic aggregate counts and evidence-backed report payload |

---

## Core Enumerations

- **`ProjectStatus`**: `active`, `archived`
- **`ArtifactStatus`**: `uploaded`, `processing`, `processed`, `failed`
- **`CertaintyStatus`**: `verified`, `probable`, `uncertain`, `mismatch`, `missing_evidence`, `conflicting_evidence`
- **`InspectionStatus`**: `created`, `pending`, `processing`, `completed`, `failed`, `needs_review`
- **`SourceType`**: `purchase_order`, `delivery_challan`, `specification`, `photograph`
- **`ObservationRole`**: `expected_record`, `delivery_record`, `physical_observation`
- **`ConditionStatus`**: `unknown`, `intact`, `damaged_packaging`, `damaged_equipment`, `unreadable_label`
- **`FindingType`**: `exact_match`, `quantity_mismatch`, `model_mismatch`, `manufacturer_mismatch`, `destination_mismatch`, `conflicting_documents`, `unreadable_label`, `damaged_packaging`, `missing_evidence`, `insufficient_visual_evidence`, `uncertain_observation`
- **`FindingSeverity`**: `info`, `warning`, `critical`
- **`ReviewDecision`**: `pending`, `approved`, `rejected`, `needs_followup`

---

## Phase 4 Reconciliation Semantics

`reconcile_observations(inspection_id, observations)` in `backend/app/services/reconciliation/engine.py` produces `Finding` records with these deterministic rules:

1. **Expected baseline:** records with `observation_role=expected_record` are deduplicated by equipment identity (normalized model, then serial, then name).
2. **Attribute comparison:** model, manufacturer, quantity, and destination are compared after lowercasing and stripping non-alphanumerics. Only attributes the expected record actually states are compared.
3. **Quantity:** counted from distinct `observed_serial_numbers` across photographs whose `quantity_is_sufficiently_observable` is `true`. Duplicate photographs therefore cannot double-count. If no photograph qualifies, the engine emits `insufficient_visual_evidence` (`uncertain`) rather than a quantity mismatch.
4. **Documents:** a delivery record disagreeing with the expected record produces `conflicting_documents` with `conflicting_evidence` certainty, citing both sources with page numbers.
5. **Unreadable evidence:** no readable model number yields `unreadable_label` (`uncertain`), never a fabricated `model_mismatch`.
6. **Escalation:** every finding except `verified` exact matches sets `requires_human_review=true`, satisfying the Phase 1 escalation invariant.

---

## Phase 5 Persistence Notes

- **Tables:** `projects`, `inspections`, `artifacts`, `observations`, `findings`, `reviews`. Indexed columns (project, status, type, certainty) support lookups while full Pydantic payloads remain the canonical JSON.
- **Files:** stored under `STORAGE_DIR` using traversal-safe relative `storage_key` values; absolute paths and `..` are rejected.
- **Uploads invalidate results:** adding a document or photograph clears findings and reviews and sets status to `pending`.
- **Analysis:** sets `processing` before work (so interrupted runs are visible), replaces findings deterministically, clears prior reviews, then sets `needs_review` or `completed`.
- **Completion rule:** `completed` only when every finding with `requires_human_review=true` has a non-`pending` review decision.
- **Duplicate rejection:** identical bytes (same SHA-256) of the same artifact kind within one inspection are rejected with HTTP 409.
