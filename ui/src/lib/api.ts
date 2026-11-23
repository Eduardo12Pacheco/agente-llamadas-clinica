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
  last_text: string | null;
  latency_p50_ms: number | null;
}

export interface CallTurn {
  idx: number;
  role: "caller" | "agent" | "system" | "human";
  source: string;
  text: string;
  interrupted: boolean;
  confidence: number | null;
  endpoint_ms: number | null;
  stt_ms: number | null;
  llm_first_token_ms: number | null;
  llm_total_ms: number | null;
  tts_first_chunk_ms: number | null;
  first_audio_ms: number | null;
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
  patient_id: string | null;
  verified: boolean;
  risk_score: number;
  summary: string | null;
  duration_ms: number | null;
  turns: CallTurn[];
  ticket: Ticket | null;
  events: Array<{ id: number; ts: string; type: string }>;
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
  simScenarios: () => fetchJson<SimScenario[]>("/sim/scenarios"),
  playScenario: (id: string) =>
    fetchJson<{ call_id: string }>(`/sim/scenarios/${encodeURIComponent(id)}/play`, {
      method: "POST",
    }),
};
