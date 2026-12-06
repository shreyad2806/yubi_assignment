/**
 * Typed HTTP client for the VoiceGuard API.
 *
 * Configure NEXT_PUBLIC_API_BASE_URL (origin or /api/v1 URL) and
 * NEXT_PUBLIC_WORKSPACE_ID. No demo fixtures or fabricated fallback data are used.
 */
export type Page<T> = {
  items: T[];
  pagination: { limit: number; offset: number; total: number; has_more: boolean };
};

export type DashboardSummary = {
  window_days: number;
  calls: number;
  findings: number;
  open_findings: number;
  critical_open_findings: number;
  completed_evaluations: number;
  violation_evaluations: number;
  violation_rate: number;
};

export type DashboardTrend = {
  date: string;
  evaluations: number;
  violations: number;
};

export type ApiCallSummary = {
  id: string;
  agent_id: string;
  external_call_id: string | null;
  started_at: string;
  ended_at: string | null;
  duration_seconds: number | null;
  direction: string;
  channel: string | null;
  status: string;
  transcript_status: string;
  customer_ref: string | null;
  created_at: string;
};

export type ApiFinding = {
  id: string;
  call_id: string;
  evaluation_run_id: string;
  policy_version_id: string;
  rule_key: string;
  severity: string;
  outcome: string;
  confidence: number | null;
  source: string;
  status: string;
  title: string | null;
  rationale: string | null;
  details: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
};

export type ApiEvidence = {
  id: string;
  transcript_segment_id: string;
  quoted_text: string;
  char_start: number;
  char_end: number;
  start_offset_ms: number;
  end_offset_ms: number;
  evidence_type: string;
  explanation: string | null;
};

export type ApiEvaluation = {
  id: string;
  call_id: string;
  status: string;
  overall_outcome: string;
  trigger_type: string;
  total_policies: number;
  passed_count: number;
  violation_count: number;
  needs_review_count: number;
  not_applicable_count: number;
  error_count: number;
  duration_ms: number;
  created_at: string;
  call_started_at: string;
  completed_at: string | null;
};

export type ApiAuditEvent = {
  id: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  call_id: string | null;
  agent_id: string | null;
  request_id: string | null;
  details: Record<string, unknown> | null;
  created_at: string;
};

export type ApiPolicySummary = {
  id: string;
  policy_key: string;
  name: string;
  description: string | null;
  category: string;
  status: string;
  current_version_number: number | null;
  created_at: string;
  updated_at: string;
};

export type ApiPolicy = ApiPolicySummary & {
  workspace_id: string;
  current_version: {
    id: string;
    policy_id: string;
    version_number: number;
    version_label: string | null;
    severity: string;
    evaluation_mode: string;
    rules: Record<string, unknown>;
    change_summary: string | null;
    rationale: string | null;
    content_hash: string;
    is_published: boolean;
    created_at: string;
  } | null;
};

export type CallInvestigation = {
  call: {
    id: string;
    agent_id: string;
    direction: string;
    status: string;
    started_at: string;
    ended_at: string | null;
    duration_seconds: number | null;
    metadata: Record<string, unknown> | null;
  };
  transcript: Array<{
    id: string;
    sequence_number: number;
    speaker: string;
    text: string;
    start_offset_ms: number;
    end_offset_ms: number;
  }>;
  evaluations: Array<{
    id: string;
    status: string;
    overall_outcome: string;
    created_at: string;
  }>;
  findings: ApiFinding[];
};

export class ApiError extends Error {
  readonly status: number;
  readonly detail: unknown;

  constructor(message: string, status: number, detail?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

function apiRoot(): string {
  const configured = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  if (!configured) throw new ApiError("NEXT_PUBLIC_API_BASE_URL is not configured.", 0);
  const normalized = configured.replace(/\/+$/, "");
  return normalized.endsWith("/api/v1") ? normalized : `${normalized}/api/v1`;
}

function workspaceId(): string {
  const id = process.env.NEXT_PUBLIC_WORKSPACE_ID?.trim();
  if (!id) throw new ApiError("NEXT_PUBLIC_WORKSPACE_ID is not configured.", 0);
  return id;
}

function queryString(params: Record<string, string | number | boolean | null | undefined>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") query.set(key, String(value));
  }
  const encoded = query.toString();
  return encoded ? `?${encoded}` : "";
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  headers.set("X-Workspace-ID", workspaceId());
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");

  let response: Response;
  try {
    response = await fetch(`${apiRoot()}${path}`, {
      ...init,
      headers,
      cache: "no-store",
    });
  } catch (error) {
    throw new ApiError(
      error instanceof Error ? error.message : "Unable to reach the VoiceGuard API.",
      0,
    );
  }

  if (!response.ok) {
    let detail: unknown;
    try {
      detail = await response.json();
    } catch {
      detail = await response.text().catch(() => "");
    }
    const message =
      typeof detail === "object" && detail !== null && "detail" in detail
        ? String((detail as { detail: unknown }).detail)
        : `VoiceGuard API request failed (${response.status}).`;
    throw new ApiError(message, response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const voiceguardApi = {
  dashboard: (days = 30) => request<DashboardSummary>(`/dashboard/summary${queryString({ days })}`),
  trends: (days = 30) => request<{ items: DashboardTrend[] }>(`/dashboard/trends${queryString({ days })}`),
  calls: (params: { limit?: number; offset?: number; agent_id?: string; status?: string; direction?: string; started_from?: string; started_to?: string; search?: string } = {}) =>
    request<Page<ApiCallSummary>>(`/calls${queryString(params)}`),
  call: (id: string) => request<ApiCallSummary & { workspace_id: string; metadata: Record<string, unknown>; updated_at: string }>(`/calls/${encodeURIComponent(id)}`),
  investigation: (id: string) => request<CallInvestigation>(`/investigations/calls/${encodeURIComponent(id)}`),
  findings: (params: { limit?: number; offset?: number; severity?: string; status?: string; call_id?: string; sort?: string; order?: string } = {}) =>
    request<Page<ApiFinding>>(`/findings${queryString(params)}`),
  finding: (id: string) => request<ApiFinding & { evidence: ApiEvidence[] }>(`/findings/${encodeURIComponent(id)}`),
  evaluations: (params: { limit?: number; offset?: number; status?: string; outcome?: string; call_id?: string } = {}) =>
    request<Page<ApiEvaluation>>(`/evaluations${queryString(params)}`),
  evaluation: (id: string) => request<Record<string, unknown>>(`/evaluations/${encodeURIComponent(id)}`),
  auditEvents: (params: { limit?: number; offset?: number; action?: string; entity_type?: string; call_id?: string } = {}) =>
    request<Page<ApiAuditEvent>>(`/audit-events${queryString(params)}`),
  policies: (params: { limit?: number; offset?: number; search?: string; status?: string; category?: string } = {}) =>
    request<Page<ApiPolicySummary>>(`/policies${queryString(params)}`),
  policy: (id: string) => request<ApiPolicy>(`/policies/${encodeURIComponent(id)}`),
  createPolicy: (payload: unknown) => request<ApiPolicy>("/policies", { method: "POST", body: JSON.stringify(payload) }),
  publishPolicyVersion: (id: string, payload: unknown) =>
    request<ApiPolicy["current_version"]>(`/policies/${encodeURIComponent(id)}/versions`, { method: "POST", body: JSON.stringify(payload) }),
  activatePolicy: (id: string) =>
    request<ApiPolicy>(`/policies/${encodeURIComponent(id)}/activate`, { method: "POST", body: "{}" }),
  archivePolicy: (id: string, reason?: string) =>
    request<ApiPolicy>(`/policies/${encodeURIComponent(id)}/archive`, { method: "POST", body: JSON.stringify({ reason }) }),
};
