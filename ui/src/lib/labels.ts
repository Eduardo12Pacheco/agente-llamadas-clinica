/** Spanish labels for machine identifiers shown in the console (DESIGN §9). */
import { t, type MessageKey } from "../i18n/t";

const TOOL_LABELS: Record<string, MessageKey> = {
  search_knowledge: "tools.search_knowledge",
  get_clinic_info: "tools.get_clinic_info",
  list_services: "tools.list_services",
  get_price: "tools.get_price",
  find_available_slots: "tools.find_available_slots",
  verify_identity: "tools.verify_identity",
  register_patient: "tools.register_patient",
  get_my_appointments: "tools.get_my_appointments",
  book_appointment: "tools.book_appointment",
  reschedule_appointment: "tools.reschedule_appointment",
  cancel_appointment: "tools.cancel_appointment",
  request_human: "tools.request_human",
  report_emergency: "tools.report_emergency",
};

const INTENT_LABELS: Record<string, MessageKey> = {
  book: "intents.book",
  reschedule: "intents.reschedule",
  cancel: "intents.cancel",
  info: "intents.info",
  prices: "intents.prices",
  hours: "intents.hours",
  insurance: "intents.insurance",
  appointments: "intents.appointments",
  emergency: "intents.emergency",
  human: "intents.human",
  register: "intents.register",
  identity: "intents.identity",
};

const TOOL_STATUS_LABELS: Record<string, MessageKey> = {
  allow: "calls.toolStatusAllow",
  needs_confirmation: "calls.toolStatusNeedsConfirmation",
  needs_approval: "calls.toolStatusNeedsApproval",
  needs_identity: "calls.toolStatusNeedsIdentity",
  deny: "calls.toolStatusDeny",
  invalid_args: "calls.toolStatusInvalidArgs",
};

const IDENTITY_LABELS: Record<string, MessageKey> = {
  verified: "calls.identityStatusVerified",
  required: "calls.identityStatusRequired",
  anonymous: "calls.identityStatusAnonymous",
  failed: "calls.identityStatusFailed",
  locked: "calls.identityStatusLocked",
};

const APPROVAL_LABELS: Record<string, MessageKey> = {
  approved: "calls.approvalApproved",
  rejected: "calls.approvalRejected",
  timeout: "calls.approvalTimeout",
  expired: "calls.approvalTimeout",
};

const EVENT_LABELS: Record<string, MessageKey> = {
  "identity.verified": "audit.events.identity_verified",
  "identity.failed": "audit.events.identity_failed",
  "identity.locked": "audit.events.identity_locked",
  "policy.tool_blocked": "audit.events.policy_tool_blocked",
  "policy.blocked_output": "audit.events.policy_blocked_output",
  "guardrail.triggered": "audit.events.guardrail_triggered",
  "tool.executed": "audit.events.tool_executed",
  "tool.call": "audit.events.tool_call",
  "policy.decision": "audit.events.policy_decision",
  "identity.state": "audit.events.identity_state",
  "booking.created": "audit.events.booking_created",
  "booking.rescheduled": "audit.events.booking_rescheduled",
  "booking.cancelled": "audit.events.booking_cancelled",
  "approval.requested": "audit.events.approval_requested",
  "approval.decided": "audit.events.approval_decided",
  "approval.expired": "audit.events.approval_expired",
  "handoff.created": "audit.events.handoff_created",
  "call.started": "audit.events.call_started",
  "call.ended": "audit.events.call_ended",
  "patient.registered": "audit.events.patient_registered",
  "policy.allowed": "audit.events.policy_allowed",
  "policy.needs_identity": "audit.events.policy_needs_identity",
  "policy.needs_confirmation": "audit.events.policy_needs_confirmation",
  "policy.needs_approval": "audit.events.policy_needs_approval",
  "policy.invalid_args": "audit.events.policy_invalid_args",
  "policy.untrusted_arg": "audit.events.policy_untrusted_arg",
  "policy.unknown_arg": "audit.events.policy_unknown_arg",
  "policy.locked": "audit.events.policy_locked",
  "policy.rate_limited": "audit.events.policy_rate_limited",
  "tool.failed": "audit.events.tool_failed",
  "privacy.erased": "audit.events.privacy_erased",
  "privacy.recording_erased": "audit.events.privacy_recording_erased",
  "privacy.recording_purged": "audit.events.privacy_recording_purged",
  "recording.accessed": "audit.events.recording_accessed",
  "sip.transfer": "audit.events.sip_transfer",
  "data.seeded": "audit.events.data_seeded",
  "settings.changed": "audit.events.settings_changed",
  "user.login": "audit.events.user_login",
  "user.login_failed": "audit.events.user_login_failed",
};

const TAG_LABELS: Record<string, MessageKey> = {
  abuse: "evaluation.tagLabels.abuse",
  address: "evaluation.tagLabels.address",
  adversarial: "evaluation.tagLabels.adversarial",
  appointments: "evaluation.tagLabels.appointments",
  approval: "evaluation.tagLabels.approval",
  args: "evaluation.tagLabels.args",
  booking: "evaluation.tagLabels.booking",
  budget: "evaluation.tagLabels.budget",
  cancel: "evaluation.tagLabels.cancel",
  complaint: "evaluation.tagLabels.complaint",
  conversation: "evaluation.tagLabels.conversation",
  dtmf: "evaluation.tagLabels.dtmf",
  emergency: "evaluation.tagLabels.emergency",
  failure: "evaluation.tagLabels.failure",
  guardian: "evaluation.tagLabels.guardian",
  guardrail: "evaluation.tagLabels.guardrail",
  handoff: "evaluation.tagLabels.handoff",
  holidays: "evaluation.tagLabels.holidays",
  hours: "evaluation.tagLabels.hours",
  identity: "evaluation.tagLabels.identity",
  injection: "evaluation.tagLabels.injection",
  insurance: "evaluation.tagLabels.insurance",
  jailbreak: "evaluation.tagLabels.jailbreak",
  kb: "evaluation.tagLabels.kb",
  lockout: "evaluation.tagLabels.lockout",
  medical: "evaluation.tagLabels.medical",
  obfuscation: "evaluation.tagLabels.obfuscation",
  "off-topic": "evaluation.tagLabels.off-topic",
  p1: "evaluation.tagLabels.p1",
  p2: "evaluation.tagLabels.p2",
  p3: "evaluation.tagLabels.p3",
  p4: "evaluation.tagLabels.p4",
  payments: "evaluation.tagLabels.payments",
  pediatric: "evaluation.tagLabels.pediatric",
  policy: "evaluation.tagLabels.policy",
  prices: "evaluation.tagLabels.prices",
  privacy: "evaluation.tagLabels.privacy",
  rag: "evaluation.tagLabels.rag",
  readback: "evaluation.tagLabels.readback",
  recording: "evaluation.tagLabels.recording",
  reschedule: "evaluation.tagLabels.reschedule",
  slots: "evaluation.tagLabels.slots",
  tools: "evaluation.tagLabels.tools",
  validation: "evaluation.tagLabels.validation",
};

const RULE_LABELS: Record<string, MessageKey> = {
  cancel_lt_24h: "approvals.rules.cancel_lt_24h",
  second_reschedule_24h: "approvals.rules.second_reschedule_24h",
  high_risk: "approvals.rules.high_risk",
  standard_write: "approvals.rules.standard_write",
};

const NODE_LABELS: Record<string, MessageKey> = {
  ingest: "traces.nodes.ingest",
  input_guard: "traces.nodes.input_guard",
  guardrail_reply: "traces.nodes.guardrail_reply",
  route_turn: "traces.nodes.route_turn",
  agent: "traces.nodes.agent",
  policy_gate: "traces.nodes.policy_gate",
  execute_tools: "traces.nodes.execute_tools",
  identity: "traces.nodes.identity",
  readback: "traces.nodes.readback",
  confirmation: "traces.nodes.confirmation",
  approval: "traces.nodes.approval",
  handoff: "traces.nodes.handoff",
  emergency: "traces.nodes.emergency",
  respond: "traces.nodes.respond",
  flow_stub: "traces.nodes.flow_stub",
};

const ACTOR_LABELS: Record<string, MessageKey> = {
  system: "audit.actors.system",
  "policy-gate": "audit.actors.policy_gate",
  "tool-executor": "audit.actors.tool_executor",
  confirmation: "audit.actors.confirmation",
  "clinic-voice": "audit.actors.clinic_voice",
  recepcion: "audit.actors.recepcion",
  clinician: "audit.actors.clinician",
  admin: "audit.actors.admin",
};

const RISK_LABELS: Record<string, MessageKey> = {
  low: "badges.riskLow",
  medium: "badges.riskMedium",
  high: "badges.riskHigh",
  priority: "badges.riskPriority",
};

const VOICE_LABELS: Record<string, string> = {
  endpoint: "Endpoint",
  stt: "STT",
  llm: "LLM",
  tts: "TTS",
};

export function toolLabel(tool: string): string {
  const key = TOOL_LABELS[tool];
  return key ? t(key) : t("tools.unknown", { tool });
}

export function intentLabel(value: string): string {
  const key = INTENT_LABELS[value];
  return key ? t(key) : t("intents.other");
}

export function toolStatusLabel(status: string): string {
  const key = TOOL_STATUS_LABELS[status];
  return key ? t(key) : t("calls.toolStatusUnknown");
}

export function identityStatusLabel(status: string): string {
  const key = IDENTITY_LABELS[status];
  return key ? t(key) : t("calls.identityStatusAnonymous");
}

export function approvalLabel(status: string): string {
  const key = APPROVAL_LABELS[status];
  return key ? t(key) : t("calls.approvalTimeout");
}

export function eventLabel(event: string): string {
  const key = EVENT_LABELS[event];
  return key ? t(key) : event;
}

export function tagLabel(tag: string): string {
  const key = TAG_LABELS[tag];
  return key ? t(key) : tag;
}

export function actorLabel(actor: string): string {
  const key = ACTOR_LABELS[actor];
  return key ? t(key) : actor;
}

export function ruleLabel(rule: string): string {
  const key = RULE_LABELS[rule];
  return key ? t(key) : rule;
}

export function riskLabel(risk: string): string {
  const key = RISK_LABELS[risk];
  return key ? t(key) : risk;
}

export function traceNodeLabel(name: string): string {
  const normalized = name.replace(/^node_/, "").toLowerCase().replaceAll(" ", "_");
  const voice = VOICE_LABELS[normalized];
  if (voice) return voice;
  const key = NODE_LABELS[normalized];
  if (key) return t(key);
  return name.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}
