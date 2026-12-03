/**
 * Shared Phase 1 domain types mirrored from backend/app/schemas/.
 */

export type ProjectStatus = "active" | "archived";

export type ArtifactStatus = "uploaded" | "processing" | "processed" | "failed";

export type CertaintyStatus =
  | "verified"
  | "probable"
  | "uncertain"
  | "mismatch"
  | "missing_evidence"
  | "conflicting_evidence";

export type InspectionStatus =
  | "created"
  | "pending"
  | "processing"
  | "completed"
  | "failed"
  | "needs_review";

export type SourceType =
  | "purchase_order"
  | "delivery_challan"
  | "specification"
  | "photograph";

export type ObservationRole =
  | "expected_record"
  | "delivery_record"
  | "physical_observation";

export type ConditionStatus =
  | "unknown"
  | "intact"
  | "damaged_packaging"
  | "damaged_equipment"
  | "unreadable_label";

export type FindingType =
  | "exact_match"
  | "quantity_mismatch"
  | "model_mismatch"
  | "manufacturer_mismatch"
  | "destination_mismatch"
  | "conflicting_documents"
  | "unreadable_label"
  | "damaged_packaging"
  | "missing_evidence"
  | "insufficient_visual_evidence"
  | "uncertain_observation";

export type FindingSeverity = "info" | "warning" | "critical";

export type ReviewDecision =
  | "pending"
  | "approved"
  | "rejected"
  | "needs_followup";

export interface ImageRegion {
  x: number;
  y: number;
  width: number;
  height: number;
  label: string | null;
}

export interface Evidence {
  evidence_id: string;
  source_id: string;
  source_type: SourceType;
  page_number: number | null;
  region: ImageRegion | null;
  attribute_name: string | null;
  extracted_text: string | null;
  extraction_confidence: number | null;
  notes: string | null;
  created_at: string;
}

export interface Project {
  project_id: string;
  name: string;
  code: string;
  site_location: string | null;
  description: string | null;
  status: ProjectStatus;
  created_at: string;
  updated_at: string;
}

export interface Equipment {
  equipment_id: string;
  project_id: string | null;
  name: string | null;
  category: string | null;
  manufacturer: string | null;
  model_number: string | null;
  serial_number: string | null;
  quantity: number | null;
  unit: string | null;
  destination: string | null;
  purchase_order_ref: string | null;
  expected_delivery_date: string | null;
  specifications: Record<string, string | number | boolean>;
}

export interface Document {
  document_id: string;
  project_id: string;
  inspection_id: string | null;
  source_type: Exclude<SourceType, "photograph">;
  filename: string;
  mime_type: "application/pdf" | "image/png" | "image/jpeg" | "text/plain";
  file_size_bytes: number;
  sha256: string;
  page_count: number | null;
  storage_key: string;
  parse_status: ArtifactStatus;
  uploaded_at: string;
}

export interface Image {
  image_id: string;
  project_id: string;
  inspection_id: string | null;
  source_type: "photograph";
  filename: string;
  mime_type: "image/jpeg" | "image/png" | "image/webp";
  file_size_bytes: number;
  sha256: string;
  width_px: number | null;
  height_px: number | null;
  capture_timestamp: string | null;
  location_hint: string | null;
  storage_key: string;
  analysis_status: ArtifactStatus;
  uploaded_at: string;
}

export interface Observation {
  observation_id: string;
  inspection_id: string;
  source_id: string;
  source_type: SourceType;
  observation_role: ObservationRole;
  equipment: Equipment;
  observed_condition: ConditionStatus;
  observed_serial_numbers: string[];
  quantity_is_sufficiently_observable: boolean | null;
  extraction_confidence: number | null;
  field_confidences: Record<string, number>;
  evidence: Evidence[];
  provider_name: string | null;
  model_id: string | null;
  warnings: string[];
  created_at: string;
}

export interface Finding {
  finding_id: string;
  inspection_id: string;
  finding_type: FindingType;
  attribute: string;
  expected_value: string | null;
  observed_value: string | null;
  certainty: CertaintyStatus;
  severity: FindingSeverity;
  extraction_confidence: number | null;
  requires_human_review: boolean;
  summary: string;
  evidence: Evidence[];
  created_at: string;
}

export interface HumanReview {
  review_id: string;
  inspection_id: string;
  finding_id: string | null;
  decision: ReviewDecision;
  reviewer_id: string;
  rationale: string | null;
  override_value: string | null;
  reviewed_at: string;
}

export interface Inspection {
  inspection_id: string;
  project_id: string;
  title: string;
  purchase_order_ref: string | null;
  status: InspectionStatus;
  document_ids: string[];
  image_ids: string[];
  observations: Observation[];
  findings: Finding[];
  reviews: HumanReview[];
  error_message: string | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface InspectionSummary {
  total_findings: number;
  verified_count: number;
  probable_count: number;
  uncertain_count: number;
  mismatch_count: number;
  missing_evidence_count: number;
  conflicting_evidence_count: number;
  human_review_required_count: number;
}

export interface InspectionReport {
  inspection_id: string;
  project_id: string;
  title: string;
  status: InspectionStatus;
  purchase_order_ref: string | null;
  summary: InspectionSummary;
  findings: Finding[];
  reviews: HumanReview[];
  generated_at: string;
}

export interface PageText {
  page_number: number;
  text: string;
  used_ocr: boolean;
  ocr_confidence: number | null;
  warnings: string[];
}

export interface DocumentExtractionResponse {
  document: Document;
  pages: PageText[];
  observations: Observation[];
  warnings: string[];
}

export interface ImagePreprocessingInfo {
  width_px: number;
  height_px: number;
  source_format: string;
  resized: boolean;
  low_resolution: boolean;
  ocr_used: boolean;
  ocr_confidence: number | null;
}

export interface ImageAnalysisResponse {
  image: Image;
  observation: Observation;
  preprocessing: ImagePreprocessingInfo;
  label_text: string | null;
  warnings: string[];
}

export interface InspectionDetail {
  inspection: Inspection;
  documents: Document[];
  images: Image[];
  summary: InspectionSummary;
}

export interface ProjectCreateInput {
  name: string;
  code: string;
  site_location?: string | null;
  description?: string | null;
}

export interface InspectionCreateInput {
  project_id: string;
  title: string;
  purchase_order_ref?: string | null;
}

export interface ReviewCreateInput {
  finding_id: string;
  reviewer_id: string;
  decision: ReviewDecision;
  rationale?: string | null;
  override_value?: string | null;
}

export interface ProviderHealth {
  provider_name: string;
  mode: string;
  ready: boolean;
  detail: string | null;
}

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  timestamp: string;
  ai_provider: ProviderHealth;
}
