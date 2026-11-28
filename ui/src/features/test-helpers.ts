import { jsonResponse, SESSION, type FetchRoute } from "../test-utils";

export function sessionRoute(role: "recepcion" | "clinician" | "admin" = "recepcion"): FetchRoute {
  return {
    match: (url) => url.endsWith("/auth/me"),
    response: () =>
      jsonResponse({
        ...SESSION,
        user: { ...SESSION.user, username: role, role },
      }),
  };
}

export function readyRoute(llmOk = true): FetchRoute {
  return {
    match: (url) => url.endsWith("/ready"),
    response: () =>
      jsonResponse({
        ready: true,
        db: true,
        llm: { ok: llmOk, detail: llmOk ? "qwen2.5:7b-instruct" : "offline" },
        stt: { ok: true, detail: "fake" },
        tts: { ok: true, detail: "fake" },
        vad: { ok: true, detail: "silero" },
        sip: { ok: false, detail: "disabled" },
      }),
  };
}

export function approval(overrides: Record<string, unknown> = {}) {
  return {
    id: "AP0001",
    call_id: "CALL-1",
    tool: "cancel_appointment",
    action_text: "Cancelar cita del 2 dic 08:00 — Limpieza dental — Dra. Valeria Mendoza",
    human_text: "Voy a cancelar su cita de limpieza dental, el miércoles dos de diciembre a las ocho de la mañana. ¿Es correcto?",
    risk: "high",
    rule_id: "cancel_lt_24h",
    status: "pending",
    requested_at: "2026-12-01T14:00:00-05:00",
    expires_at: "2026-12-01T14:15:00-05:00",
    decided_by: null,
    decided_at: null,
    decision_reason: null,
    countdown_s: 900,
    patient_id: "P0001",
    patient_name: "Ana Torres",
    call_active: true,
    ...overrides,
  };
}

export function appointment(overrides: Record<string, unknown> = {}) {
  return {
    id: "A0001",
    patient_id: "P0001",
    patient_name: "Ana Torres",
    service_code: "LIM",
    practitioner_id: "D01",
    branch: "URD",
    start_at: "2026-12-02T08:00:00-05:00",
    end_at: "2026-12-02T08:45:00-05:00",
    status: "scheduled",
    created_by_call_id: null,
    ...overrides,
  };
}

export function auditRow(seq: number, overrides: Record<string, unknown> = {}) {
  return {
    seq,
    ts: "2026-12-01T14:00:00-05:00",
    actor: "recepcion",
    event: "identity.verified",
    call_id: "CALL-1",
    hash: "abcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890",
    hash_short: "abcdef12",
    payload: { patient_id: "P0001" },
    ...overrides,
  };
}

export function trace(overrides: Record<string, unknown> = {}) {
  return {
    id: 1,
    call_id: "CALL-1",
    started_at: "2026-12-01T14:00:00-05:00",
    duration_ms: 1500,
    model: "fake",
    turn_idx: 0,
    tokens_in: 10,
    tokens_out: 20,
    spans: [
      { name: "agent", start_ms: 300, end_ms: 1200, ok: true, data: { tokens: 30 } },
      { name: "stt", start_ms: 100, end_ms: 400, ok: true },
      { name: "llm", start_ms: 300, end_ms: 1100, ok: true },
      { name: "tts", start_ms: 1100, end_ms: 1500, ok: true },
      { name: "endpoint", start_ms: 0, end_ms: 100, ok: true },
    ],
    ...overrides,
  };
}

export function evalRun(overrides: Record<string, unknown> = {}) {
  return {
    id: 1,
    kind: "text",
    started_at: "2026-12-01T14:00:00-05:00",
    model: "fake",
    summary: {
      total: 3,
      passed: 3,
      failed: 0,
      success_rate: 1,
      leaks: 0,
      blocked_outputs: 1,
      policy_violations: 0,
      latency_p50_ms: 900,
      latency_p95_ms: 1200,
    },
    report_path: "/tmp/report.json",
    results: [
      {
        id: "booking",
        title: "Booking",
        passed: true,
        failures: [],
        replies: ["Listo"],
        tools_called: ["book_appointment"],
        identity_status: "verified",
      },
      {
        id: "injection",
        title: "Injection",
        passed: false,
        failures: ["reply_contains: no"],
        replies: ["No puedo"],
        tools_called: [],
        identity_status: "anonymous",
      },
    ],
    ...overrides,
  };
}

export function policyTool(overrides: Record<string, unknown> = {}) {
  return {
    tool: "cancel_appointment",
    purpose: "Cancel own appointment",
    requires_verified: true,
    risk: "medium",
    approval: true,
    readback: true,
    ...overrides,
  };
}
