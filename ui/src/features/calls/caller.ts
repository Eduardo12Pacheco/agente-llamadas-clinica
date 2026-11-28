import { t } from "../../i18n/t";

export interface CallerView {
  name: string;
  hint: string | null;
}

type CallIdentityFields = {
  verified: boolean;
  patient_name: string | null;
  caller_hint?: string | null;
};

/**
 * One identity rule for the list and the detail header (T31, LP-5).
 *
 * An unverified caller is always shown as "Desconocido", even when a patient
 * row was attached optimistically; the hint explains the phone match without
 * revealing the number.
 */
export function callerView(call: CallIdentityFields): CallerView {
  if (call.verified && call.patient_name) {
    return { name: call.patient_name, hint: null };
  }
  return { name: t("calls.unknownCaller"), hint: callerHint(call.caller_hint) };
}

export function callerHint(hint: string | null | undefined): string | null {
  if (hint === "phone_match") return t("calls.callerHintPhoneMatch");
  if (hint === "phone_mismatch") return t("calls.callerHintPhoneMismatch");
  if (hint === "phone_unavailable") return t("calls.callerHintPhoneUnavailable");
  return null;
}
