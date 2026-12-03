import type {
  DocumentExtractionResponse,
  HealthResponse,
  HumanReview,
  ImageAnalysisResponse,
  Inspection,
  InspectionCreateInput,
  InspectionDetail,
  InspectionReport,
  Project,
  ProjectCreateInput,
  ReviewCreateInput,
} from "@/types/domain";

const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";

type DocumentSourceType = "purchase_order" | "delivery_challan" | "specification";

interface ErrorEnvelope {
  error?: { code?: string; message?: string };
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(message: string, status: number, code = `http_${status}`) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export function getApiBaseUrl(): string {
  return process.env.NEXT_PUBLIC_API_BASE_URL || DEFAULT_API_BASE_URL;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  headers.set("Accept", "application/json");

  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });

  if (!response.ok) {
    let message = `Request failed with status ${response.status}.`;
    let code = `http_${response.status}`;
    try {
      const body = (await response.json()) as ErrorEnvelope;
      if (body.error?.message) {
        message = body.error.message;
      }
      if (body.error?.code) {
        code = body.error.code;
      }
    } catch {
      // Non-JSON error body; keep the generic message.
    }
    throw new ApiError(message, response.status, code);
  }

  return (await response.json()) as T;
}

function jsonRequest<T>(path: string, method: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message;
  }
  if (error instanceof Error) {
    return error.message;
  }
  return "Unexpected error.";
}

export function fetchBackendHealth(): Promise<HealthResponse> {
  return request<HealthResponse>("/health");
}

// --------------------------------------------------------------------- projects

export function listProjects(): Promise<Project[]> {
  return request<Project[]>("/api/projects");
}

export function getProject(projectId: string): Promise<Project> {
  return request<Project>(`/api/projects/${encodeURIComponent(projectId)}`);
}

export function createProject(input: ProjectCreateInput): Promise<Project> {
  return jsonRequest<Project>("/api/projects", "POST", input);
}

// ------------------------------------------------------------------ inspections

export function listInspections(projectId?: string): Promise<Inspection[]> {
  const query = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
  return request<Inspection[]>(`/api/inspections${query}`);
}

export function createInspection(input: InspectionCreateInput): Promise<Inspection> {
  return jsonRequest<Inspection>("/api/inspections", "POST", input);
}

export function getInspection(inspectionId: string): Promise<InspectionDetail> {
  return request<InspectionDetail>(
    `/api/inspections/${encodeURIComponent(inspectionId)}`,
  );
}

export function analyzeInspection(inspectionId: string): Promise<InspectionReport> {
  return request<InspectionReport>(
    `/api/inspections/${encodeURIComponent(inspectionId)}/analyze`,
    { method: "POST" },
  );
}

export function getInspectionReport(inspectionId: string): Promise<InspectionReport> {
  return request<InspectionReport>(
    `/api/inspections/${encodeURIComponent(inspectionId)}/report`,
  );
}

export function submitReview(
  inspectionId: string,
  input: ReviewCreateInput,
): Promise<HumanReview> {
  return jsonRequest<HumanReview>(
    `/api/inspections/${encodeURIComponent(inspectionId)}/review`,
    "POST",
    input,
  );
}

// ---------------------------------------------------------------------- uploads

export function uploadDocument(
  inspectionId: string,
  file: File,
  sourceType: DocumentSourceType,
): Promise<DocumentExtractionResponse> {
  const form = new FormData();
  form.append("file", file);
  form.append("source_type", sourceType);
  return request<DocumentExtractionResponse>(
    `/api/inspections/${encodeURIComponent(inspectionId)}/documents`,
    { method: "POST", body: form },
  );
}

export function uploadPhotograph(
  inspectionId: string,
  file: File,
  locationHint?: string,
): Promise<ImageAnalysisResponse> {
  const form = new FormData();
  form.append("file", file);
  if (locationHint && locationHint.trim()) {
    form.append("location_hint", locationHint.trim());
  }
  return request<ImageAnalysisResponse>(
    `/api/inspections/${encodeURIComponent(inspectionId)}/photographs`,
    { method: "POST", body: form },
  );
}
