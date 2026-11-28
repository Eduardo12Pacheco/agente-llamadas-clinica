/** Typed access to the operator API (`/api/v1`, D26/D27). */
export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export interface User {
  id: number;
  username: string;
  role: "recepcion" | "clinician" | "admin";
}

export interface SessionResponse {
  user: User;
  csrf_token: string;
}

export interface ServiceStatus {
  ok: boolean;
  detail: string;
}

export interface SettingsResponse {
  values: Record<string, unknown>;
  secrets: Record<string, { configured: boolean }>;
  stt_models: Array<Record<string, unknown>>;
  voices: Array<Record<string, unknown>>;
  devices: Record<string, Array<Record<string, unknown>>>;
}

export interface ReadyResponse {
  ready: boolean;
  db: boolean;
  llm: ServiceStatus;
  stt: ServiceStatus;
  tts: ServiceStatus;
  vad: ServiceStatus;
  sip: ServiceStatus;
}

export interface CallSummary {
  id: string;
  channel: string;
  started_at: string;
  duration_ms: number | null;
  owner: string;
  status: string;
  patient_id: string | null;
  patient_name: string | null;
  verified: boolean;
  caller_hint: string | null;
  last_text: string | null;
  latency_p50_ms: number | null;
}

export interface DecisionStep {
  step: string;
  status?: string;
  kinds?: string[];
  value?: string;
  tool?: string;
  executed?: boolean;
  [key: string]: unknown;
}

export interface CallTurn {
  idx: number;
  role: "caller" | "agent" | "system" | "human";
  source: string;
  text: string;
  interrupted: boolean;
  confidence: number | null;
  started_ms: number | null;
  ended_ms: number | null;
  endpoint_ms: number | null;
  stt_ms: number | null;
  llm_first_token_ms: number | null;
  llm_total_ms: number | null;
  tts_first_chunk_ms: number | null;
  first_audio_ms: number | null;
  decisions: DecisionStep[];
  trace_id: number | null;
  trace_turn: number | null;
}

export interface BlockedTool {
  tool: string;
  reason: string;
  attempted: boolean;
}

export interface CallIdentity {
  status: string;
  attempts_left: number;
  cedula_requested: boolean;
  cedula_collected: boolean;
  cedula_match: boolean | null;
  blocked_tools: BlockedTool[];
}

export interface Ticket {
  id: string;
  reason: string;
  priority: string;
  status: string;
  summary: string | null;
  created_at: string;
}

export interface CallDetail {
  id: string;
  channel: string;
  status: string;
  owner: string;
  started_at: string;
  ended_at: string | null;
  end_reason: string | null;
  caller_label: string | null;
  caller_hint: string | null;
  patient_id: string | null;
  patient_name: string | null;
  verified: boolean;
  risk_score: number;
  summary: string | null;
  duration_ms: number | null;
  state: string;
  recording_available: boolean;
  identity: CallIdentity;
  turns: CallTurn[];
  ticket: Ticket | null;
  events: Array<{ id: number; ts: string; type: string }>;
}

export interface Approval {
  id: string;
  call_id: string;
  tool: string;
  action_text: string;
  human_text: string;
  risk: string;
  rule_id: string;
  status: string;
  requested_at: string;
  expires_at: string;
  decided_by: string | null;
  decided_at: string | null;
  decision_reason: string | null;
  countdown_s: number | null;
  patient_id: string | null;
  patient_name: string | null;
  call_active: boolean;
}

export interface Appointment {
  id: string;
  patient_id: string;
  patient_name: string | null;
  service_code: string;
  practitioner_id: string;
  branch: string;
  start_at: string;
  end_at: string;
  status: string;
  created_by_call_id: string | null;
}

export interface AuditRow {
  seq: number;
  ts: string;
  actor: string;
  event: string;
  call_id: string | null;
  hash: string;
  hash_short: string;
  payload: Record<string, unknown>;
}

export interface ChainStatus {
  ok: boolean;
  count: number;
  first_bad_seq: number | null;
}

export interface TraceSpan {
  name: string;
  start_ms?: number;
  end_ms?: number;
  duration_ms?: number;
  ok?: boolean;
  status?: "ok" | "error";
  data?: unknown;
  detail?: unknown;
}

export interface Trace {
  id: number;
  call_id: string;
  started_at: string;
  duration_ms: number;
  model: string;
  turn_idx: number | null;
  tokens_in: number;
  tokens_out: number;
  spans: TraceSpan[];
}

export interface EvalResult {
  id: string;
  title: string;
  passed: boolean;
  failures: string[];
  replies: string[];
  tools_called: string[];
  identity_status: string | null;
}

export interface EvalRun {
  id: number;
  kind: string;
  started_at: string;
  model: string;
  summary: Record<string, unknown>;
  report_path: string | null;
  results: EvalResult[];
}

export interface EvalScenario {
  id: string;
  title: string;
  tags: string[];
  adversarial: boolean;
}

export interface PolicyTool {
  tool: string;
  purpose: string;
  requires_verified: boolean;
  risk: string;
  approval: boolean;
  readback: boolean;
}

export interface SipStatus {
  enabled: boolean;
  audiosocket_listening: boolean;
  ami_ok: boolean;
  endpoints: Record<string, string>;
  detail: string;
}

export interface SimScenario {
  id: string;
  title: string;
  description: string;
  patient: string | null;
  turns: number;
}

export interface Patient {
  id: string;
  full_name: string;
  cedula: string;
  birth_date: string;
  sex: string;
  phone: string;
  email: string;
  preferred_branch: string;
  insurer: string | null;
  guardian_id: string | null;
  clinical?: {
    allergies: string;
    treatment_plan: string;
    notes: string;
    last_diagnosis: string;
  } | null;
}

export interface CallEvent {
  id: number;
  ts: string;
  type: string;
  call_id: string | null;
  data: Record<string, unknown>;
}

export interface CallFilters {
  status?: string;
  owner?: string;
  q?: string;
  limit?: number;
  before?: string;
}

const API_BASE = "/api/v1";
const UNAUTHORIZED_EVENT = "clinic:unauthorized";

let csrfToken: string | null = null;

export function setCsrfToken(token: string | null): void {
  csrfToken = token;
}

export function getCsrfToken(): string | null {
  return csrfToken;
}

export function unauthorizedEventName(): string {
  return UNAUTHORIZED_EVENT;
}

const UNSAFE = new Set(["POST", "PUT", "PATCH", "DELETE"]);

function queryString(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  const encoded = search.toString();
  return encoded ? `?${encoded}` : "";
}

export async function fetchJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (init.body !== undefined && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (UNSAFE.has(method) && csrfToken) headers.set("X-CSRF-Token", csrfToken);
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      method,
      headers,
      credentials: "include",
    });
  } catch (error) {
    throw new ApiError(0, error instanceof Error ? error.message : "network error");
  }
  if (response.status === 401) {
    csrfToken = null;
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
  }
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      // The response had no JSON body; keep the status text.
    }
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  me: () => fetchJson<SessionResponse>("/auth/me"),
  login: (username: string, password: string) =>
    fetchJson<SessionResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  logout: () => fetchJson<void>("/auth/logout", { method: "POST" }),
  ready: () => fetchJson<ReadyResponse>("/ready"),
  settings: () => fetchJson<SettingsResponse>("/settings"),
  calls: (filters: CallFilters = {}) =>
    fetchJson<CallSummary[]>(`/calls${queryString({ ...filters })}`),
  call: (id: string) => fetchJson<CallDetail>(`/calls/${encodeURIComponent(id)}`),
  takeover: (id: string) =>
    fetchJson<{ transferred: boolean }>(`/calls/${encodeURIComponent(id)}/takeover`, {
      method: "POST",
    }),
  returnToAgent: (id: string) =>
    fetchJson<{ transferred: boolean }>(`/calls/${encodeURIComponent(id)}/return-to-agent`, {
      method: "POST",
    }),
  hangup: (id: string) =>
    fetchJson<unknown>(`/calls/${encodeURIComponent(id)}/hangup`, { method: "POST" }),
  patient: (id: string, includeClinical: boolean) =>
    fetchJson<Patient>(
      `/patients/${encodeURIComponent(id)}${includeClinical ? "?include=clinical" : ""}`,
    ),
  recordingUrl: (id: string) => `${API_BASE}/calls/${encodeURIComponent(id)}/recording`,
  eventsUrl: (callId?: string) =>
    `${API_BASE}/events${callId ? `?call_id=${encodeURIComponent(callId)}` : ""}`,
  approvals: (status = "pending") =>
    fetchJson<Approval[]>(`/approvals${queryString({ status })}`),
  decideApproval: (id: string, decision: "approve" | "reject", reason?: string) =>
    fetchJson<Approval>(`/approvals/${encodeURIComponent(id)}/decision`, {
      method: "POST",
      body: JSON.stringify({ decision, reason: reason || undefined }),
    }),
  appointments: (filters: {
    from?: string;
    to?: string;
    branch?: string;
    practitioner?: string;
  } = {}) =>
    fetchJson<Appointment[]>(
      `/appointments${queryString({ from: filters.from, to: filters.to, branch: filters.branch, practitioner: filters.practitioner })}`,
    ),
  audit: (filters: {
    event?: string;
    actor?: string;
    call_id?: string;
    limit?: number;
  } = {}) =>
    fetchJson<AuditRow[]>(
      `/audit${queryString({ event: filters.event, actor: filters.actor, call_id: filters.call_id, limit: filters.limit })}`,
    ),
  verifyAudit: () => fetchJson<ChainStatus>("/audit/verify"),
  auditExportUrl: () => `${API_BASE}/audit/export.csv`,
  traces: (filters: { call_id?: string; limit?: number } = {}) =>
    fetchJson<Trace[]>(`/traces${queryString({ call_id: filters.call_id, limit: filters.limit })}`),
  trace: (id: number) => fetchJson<Trace>(`/traces/${id}`),
  evalLatest: () => fetchJson<EvalRun | null>("/eval/latest"),
  evalHistory: () => fetchJson<EvalRun[]>("/eval/history"),
  evalScenarios: () => fetchJson<EvalScenario[]>("/eval/scenarios"),
  runEval: (kind: "text" | "audio", model: "fake" | "ollama") =>
    fetchJson<{ run_id: string }>("/eval/run", {
      method: "POST",
      body: JSON.stringify({ kind, model }),
    }),
  policyTools: () => fetchJson<PolicyTool[]>("/policy/tools"),
  erasePatient: (patientId: string) =>
    fetchJson<{ ok: boolean; patient_id: string }>(
      `/privacy/erase/${encodeURIComponent(patientId)}`,
      { method: "POST" },
    ),
  seedData: () =>
    fetchJson<{ ok: boolean; patients: number; appointments: number }>("/admin/seed", {
      method: "POST",
    }),
  updateSettings: (values: Record<string, unknown>) =>
    fetchJson<SettingsResponse>("/settings", {
      method: "PUT",
      body: JSON.stringify({ values }),
    }),
  setOpenAiKey: (apiKey: string) =>
    fetchJson<void>("/settings/secrets/openai", {
      method: "PUT",
      body: JSON.stringify({ api_key: apiKey }),
    }),
  testLlm: () =>
    fetchJson<ServiceStatus>("/settings/test-llm", { method: "POST" }),
  downloadStt: (model: string) =>
    fetchJson<{ ok: boolean }>(
      `/settings/stt/download${queryString({ model })}`,
      { method: "POST" },
    ),
  sipStatus: () => fetchJson<SipStatus>("/sip/status"),
  previewTts: async (text: string): Promise<Blob> => {
    const headers = new Headers({ "Content-Type": "application/json" });
    if (csrfToken) headers.set("X-CSRF-Token", csrfToken);
    const response = await fetch(`${API_BASE}/tts/preview`, {
      method: "POST",
      headers,
      credentials: "include",
      body: JSON.stringify({ text }),
    });
    if (!response.ok) throw new ApiError(response.status, response.statusText);
    return response.blob();
  },
  simScenarios: () => fetchJson<SimScenario[]>("/sim/scenarios"),
  playScenario: (id: string) =>
    fetchJson<{ call_id: string }>(`/sim/scenarios/${encodeURIComponent(id)}/play`, {
      method: "POST",
    }),
};
