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
