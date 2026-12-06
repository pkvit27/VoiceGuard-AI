const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || "/api/v1";

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code = "API_ERROR") {
    super(message);
    this.status = status;
    this.code = code;
  }
}

function getToken(): string | null {
  return localStorage.getItem("vg_token");
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(init.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
  });

  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    let code = `HTTP_${res.status}`;
    try {
      const data = await res.json();
      if (data?.error?.message) {
        msg = data.error.message;
        code = data.error.code || code;
      } else if (data?.detail?.message) {
        msg = data.detail.message;
        code = data.detail.code || code;
      } else if (typeof data?.detail === "string") {
        msg = data.detail;
      }
    } catch {
      // non-json error response
    }
    throw new ApiError(msg, res.status, code);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export async function downloadBlob(path: string, filename: string): Promise<void> {
  const token = getToken();
  const headers = new Headers();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const res = await fetch(`${API_BASE}${path}`, { headers });
  if (!res.ok) {
    throw new ApiError(`Export failed (${res.status})`, res.status);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export interface UserInfo {
  id: string;
  tenant_id: string;
  email: string;
  full_name: string;
  role: "admin" | "analyst" | "viewer";
  is_active: boolean;
  created_at: string;
}

export interface TenantInfo {
  id: string;
  name: string;
  slug: string;
  plan: string;
  is_active: boolean;
  created_at: string;
}

export interface PermissionMatrixResponse {
  active_role: string;
  granted: string[];
  matrix: {
    admin: string[];
    analyst: string[];
    viewer: string[];
  };
}

export interface OverviewAnalytics {
  total_calls: number;
  safe_calls: number;
  unsafe_calls: number;
  needs_review_calls: number;
  queued_calls: number;
  open_alerts: number;
  critical_alerts: number;
  total_findings: number;
  severity_breakdown: Array<{ severity: string; count: number }>;
  category_breakdown: Array<{ category: string; count: number }>;
  daily_trends: Array<{
    date: string;
    total_calls: number;
    safe_calls: number;
    unsafe_calls: number;
    findings: number;
  }>;
  latency: { p50_ms: number; p95_ms: number; p99_ms: number; avg_ms: number };
  llm_mode: string;
  simulated_calls_count: number;
}

export interface CallSummary {
  id: string;
  tenant_id: string;
  external_call_id: string;
  agent_id: string | null;
  agent_name: string | null;
  status: string;
  safety_status: string;
  risk_score: number;
  highest_severity: string;
  findings_count: number;
  events_count: number;
  is_simulated: boolean;
  started_at: string;
  analyzed_at: string | null;
  processing_latency_ms: number | null;
  created_at: string;
}

export interface CallDetail extends CallSummary {
  metadata_json: Record<string, unknown>;
  events: Array<{
    id: string;
    event_id: string;
    sequence_num: number;
    speaker: string;
    masked_text: string;
    timestamp: string;
    metadata_json: Record<string, unknown>;
  }>;
  findings: Array<{
    id: string;
    transcript_event_id: string | null;
    policy_id: string | null;
    analysis_run_id: string | null;
    category: string;
    rule_id: string;
    title: string;
    severity: string;
    confidence: number;
    detector_type: string;
    evidence_text: string;
    char_start: number | null;
    char_end: number | null;
    explanation: string;
    review_status: string;
    is_ai_generated: boolean;
    created_at: string;
  }>;
  analysis_runs: Array<{
    id: string;
    trigger_source: string;
    status: string;
    deterministic_ms: number;
    llm_ms: number;
    total_ms: number;
    llm_provider: string;
    llm_model: string;
    llm_prompt_version: string;
    llm_status: string;
    llm_confidence: number | null;
    llm_raw_summary: string | null;
    error_message: string | null;
    created_at: string;
  }>;
}

export interface AlertItem {
  id: string;
  tenant_id: string;
  call_id: string;
  external_call_id: string | null;
  finding_id: string;
  title: string;
  category: string;
  severity: string;
  status: string;
  assigned_to_user_id: string | null;
  evidence_text: string | null;
  explanation: string | null;
  confidence: number | null;
  is_ai_generated: boolean;
  investigation_notes: Array<{
    author_email: string;
    note: string;
    status_change: string;
    created_at: string;
  }>;
  resolution_summary: string | null;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
}

export interface PolicyItem {
  id: string;
  tenant_id: string;
  code: string;
  name: string;
  description: string;
  category: string;
  severity: string;
  threshold: number;
  enabled: boolean;
  config_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface EvaluationRunResult {
  total_cases: number;
  confusion_matrix: { tp: number; fp: number; tn: number; fn: number };
  precision: number;
  recall: number;
  f1: number;
  accuracy: number;
  category_metrics: Array<{
    category: string;
    support: number;
    tp: number;
    fp: number;
    fn: number;
    precision: number;
    recall: number;
    f1: number;
  }>;
  false_positives: Array<{
    case_id: string;
    name: string;
    category: string;
    expected_unsafe: boolean;
    predicted_unsafe: boolean;
    expected_categories: string[];
    predicted_categories: string[];
    outcome: string;
    findings_count: number;
    explanation: string;
  }>;
  false_negatives: Array<{
    case_id: string;
    name: string;
    category: string;
    expected_unsafe: boolean;
    predicted_unsafe: boolean;
    expected_categories: string[];
    predicted_categories: string[];
    outcome: string;
    findings_count: number;
    explanation: string;
  }>;
  results: Array<{
    case_id: string;
    name: string;
    category: string;
    expected_unsafe: boolean;
    predicted_unsafe: boolean;
    expected_categories: string[];
    predicted_categories: string[];
    outcome: string;
    findings_count: number;
    explanation: string;
  }>;
  executed_at: string;
}

export const api = {
  login: (email: string, password: string) =>
    request<{ access_token: string; refresh_token?: string; user: UserInfo; tenant: TenantInfo; permissions?: string[] }>(
      "/auth/login",
      {
        method: "POST",
        body: JSON.stringify({ email, password }),
      }
    ),
  refreshSession: (refresh_token: string) =>
    request<{ access_token: string; refresh_token?: string; user: UserInfo; tenant: TenantInfo; permissions?: string[] }>(
      "/auth/refresh",
      {
        method: "POST",
        body: JSON.stringify({ refresh_token }),
      }
    ),
  logoutSession: () => request<{ status: string }>("/auth/logout", { method: "POST" }),
  changePassword: (current_password: string, new_password: string) =>
    request<{ status: string }>("/auth/change-password", {
      method: "POST",
      body: JSON.stringify({ current_password, new_password }),
    }),
  listApiKeys: () =>
    request<
      Array<{
        id: string;
        tenant_id: string;
        name: string;
        key_prefix: string;
        role: string;
        is_active: boolean;
        last_used_at: string | null;
        expires_at: string | null;
        created_at: string;
      }>
    >("/auth/api-keys"),
  createApiKey: (data: { name: string; role: string; expires_in_days?: number }) =>
    request<{
      id: string;
      name: string;
      key_prefix: string;
      role: string;
      secret_key: string;
      expires_at: string | null;
      created_at: string;
      is_active: boolean;
      tenant_id: string;
      last_used_at: string | null;
    }>("/auth/api-keys", { method: "POST", body: JSON.stringify(data) }),
  revokeApiKey: (keyId: string) => request<void>(`/auth/api-keys/${keyId}`, { method: "DELETE" }),
  me: () => request<{ user: UserInfo; tenant: TenantInfo; permissions?: string[] }>("/auth/me"),
  getPermissions: () => request<PermissionMatrixResponse>("/auth/permissions"),
  listUsers: () => request<UserInfo[]>("/auth/users"),
  createUser: (data: { email: string; full_name: string; password: string; role: string }) =>
    request<UserInfo>("/auth/users", { method: "POST", body: JSON.stringify(data) }),
  updateUser: (userId: string, data: { role?: "admin" | "analyst" | "viewer"; is_active?: boolean }) =>
    request<UserInfo>(`/auth/users/${userId}`, { method: "PATCH", body: JSON.stringify(data) }),
  listAgents: () =>
    request<
      Array<{
        id: string;
        external_agent_id: string;
        name: string;
        description: string | null;
        voice_provider: string;
        model_name: string;
        risk_tier: string;
        containment_status?: string;
        containment_reason?: string | null;
        is_active: boolean;
      }>
    >("/agents"),
  updateAgentContainment: (
    agentId: string,
    containment_status: "active" | "restricted" | "quarantined",
    reason?: string
  ) =>
    request<{
      id: string;
      external_agent_id: string;
      containment_status: string;
      containment_reason: string | null;
    }>(`/agents/${agentId}/containment`, {
      method: "PATCH",
      body: JSON.stringify({ containment_status, reason }),
    }),
  verifyAgentAction: (body: {
    agent_id: string;
    tool_name: string;
    arguments?: Record<string, unknown>;
    authorized: boolean;
    auth_method?: string;
    llm_recommendation?: "approve" | "deny" | "review";
    auto_contain?: boolean;
  }) =>
    request<{
      allowed: boolean;
      decision: string;
      invariant_code: string;
      reason: string;
      containment_triggered: boolean;
      agent_containment_status: string;
      violated_invariants: string[];
      checks?: Array<{ code: string; name: string; status: "PASS" | "FAIL"; detail: string }>;
      eval_ms?: number;
      audit_event_id?: string;
    }>("/governance/verify-action", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  listGovernanceEvents: (limit = 15) =>
    request<{
      metrics: {
        checks_total: number;
        denials_total: number;
        containment_triggers_total: number;
      };
      events: Array<{
        id: string;
        actor_email: string;
        action: string;
        resource_id: string | null;
        details_json: Record<string, unknown>;
        created_at: string;
      }>;
    }>(`/governance/events?limit=${limit}`),
  overview: () => request<OverviewAnalytics>("/analytics/overview"),
  performance: () =>
    request<{
      target_daily_calls: number;
      target_calls_per_sec: number;
      redis_connected: boolean;
      queue_depth: number;
      max_queue_depth: number;
      backpressure_active: boolean;
      recent_analyzed_count: number;
      measured_throughput_cps: number;
      latency: { p50_ms: number; p95_ms: number; p99_ms: number; avg_ms: number };
      error_rate: number;
      worker_status: string;
      last_benchmark: Record<string, unknown> | null;
    }>("/metrics/performance"),
  runBenchmark: (calls = 20) =>
    request<Record<string, unknown>>("/load-test/run", {
      method: "POST",
      body: JSON.stringify({ calls, run_sync: true }),
    }),
  health: () =>
    request<{
      status: string;
      database: string;
      redis: string;
      queue_depth: number;
      llm_mode: string;
      timestamp: string;
    }>("/health"),
  listCalls: (params: Record<string, string | number | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    return request<Paginated<CallSummary>>(`/calls?${qs.toString()}`);
  },
  getCall: (id: string) => request<CallDetail>(`/calls/${id}`),
  reanalyzeCall: (id: string) => request(`/calls/${id}/analyze`, { method: "POST" }),
  simulate: (count: number, scenario: string, run_sync = true) =>
    request<{ generated_calls: number; generated_events: number; call_ids: string[]; mode: string }>(
      "/ingest/simulate",
      { method: "POST", body: JSON.stringify({ count, scenario, run_sync }) }
    ),
  uploadTranscriptFile: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<{ accepted: number; duplicates: number; calls_queued: number; call_ids: string[] }>(
      "/ingest/upload",
      { method: "POST", body: fd }
    );
  },
  listAlerts: (params: Record<string, string | number | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    return request<Paginated<AlertItem>>(`/alerts?${qs.toString()}`);
  },
  updateAlert: (
    id: string,
    body: { status?: string; note?: string; resolution_summary?: string }
  ) => request<AlertItem>(`/alerts/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  listPolicies: () => request<PolicyItem[]>("/policies"),
  createPolicy: (body: {
    code: string;
    name: string;
    description: string;
    category: string;
    severity: string;
    threshold: number;
    enabled: boolean;
    config_json: Record<string, unknown>;
  }) => request<PolicyItem>("/policies", { method: "POST", body: JSON.stringify(body) }),
  updatePolicy: (id: string, body: Partial<PolicyItem>) =>
    request<PolicyItem>(`/policies/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  listEvalCases: () =>
    request<
      Array<{
        id: string;
        name: string;
        category: string;
        expected_unsafe: boolean;
        expected_categories: string[];
        notes: string | null;
      }>
    >("/evaluation/cases"),
  createEvalCase: (body: {
    name: string;
    category: string;
    transcript_json: Array<{ speaker: string; text: string }>;
    expected_unsafe: boolean;
    expected_categories: string[];
    notes?: string;
  }) => request("/evaluation/cases", { method: "POST", body: JSON.stringify(body) }),
  runEvaluation: () => request<EvaluationRunResult>("/evaluation/run", { method: "POST" }),
  listAuditLogs: (params: Record<string, string | number | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") qs.set(k, String(v));
    });
    return request<
      Paginated<{
        id: string;
        actor_email: string;
        actor_role: string;
        action: string;
        resource_type: string;
        resource_id: string | null;
        details_json: Record<string, unknown>;
        created_at: string;
      }>
    >(`/audit-logs?${qs.toString()}`);
  },
  exportReport: (format: "csv" | "pdf", severity?: string, safety_status?: string) => {
    const qs = new URLSearchParams({ format });
    if (severity) qs.set("severity", severity);
    if (safety_status) qs.set("safety_status", safety_status);
    return downloadBlob(`/reports/export?${qs.toString()}`, `voiceguard_audit_report.${format}`);
  },
};
