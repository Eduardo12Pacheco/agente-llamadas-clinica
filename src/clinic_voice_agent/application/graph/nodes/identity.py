"""Deterministic identity flow: cédula, read-back, birth date and lockout (T9).

The node never asks the model for personal data: it transitions through the
documented D18 states, reads every speech input back, and delegates the final
cédula + birth-date check to :class:`IdentityService`.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from langgraph.runtime import Runtime

from clinic_voice_agent.application.graph.context import CallRuntime, require_context
from clinic_voice_agent.application.graph.state import (
    VoiceState,
    identity_from_dict,
    identity_to_dict,
)
from clinic_voice_agent.application.services.identity import VerifyOutcome, VerifyResult
from clinic_voice_agent.application.trace import traced
from clinic_voice_agent.domain.cedula import validate_cedula
from clinic_voice_agent.domain.identity import LOCK_DURATION, IdentityState, IdentityStatus
from clinic_voice_agent.domain.speech.confirm import classify_confirmation
from clinic_voice_agent.domain.speech.dates_parse import parse_spoken_date
from clinic_voice_agent.domain.speech.datetime_es import birthdate_to_words
from clinic_voice_agent.domain.speech.digits import extract_cedula, spoken_to_digits
from clinic_voice_agent.domain.speech.numbers import digits_to_words
from clinic_voice_agent.locale import es_ec

MAX_INPUT_RETRIES = 3

#: Table-driven state transitions (D18); events are the only accepted inputs.
IDENTITY_TRANSITIONS: dict[tuple[IdentityStatus, str], IdentityStatus] = {
    (IdentityStatus.ANONYMOUS, "start"): IdentityStatus.COLLECTING_CEDULA,
    (IdentityStatus.COLLECTING_CEDULA, "accepted"): IdentityStatus.CONFIRMING_CEDULA,
    (IdentityStatus.COLLECTING_CEDULA, "dtmf_accepted"): IdentityStatus.COLLECTING_DOB,
    (IdentityStatus.CONFIRMING_CEDULA, "yes"): IdentityStatus.COLLECTING_DOB,
    (IdentityStatus.CONFIRMING_CEDULA, "no"): IdentityStatus.COLLECTING_CEDULA,
    (IdentityStatus.COLLECTING_DOB, "accepted"): IdentityStatus.CONFIRMING_DOB,
    (IdentityStatus.CONFIRMING_DOB, "yes"): IdentityStatus.VERIFIED,
    (IdentityStatus.CONFIRMING_DOB, "no"): IdentityStatus.COLLECTING_DOB,
}


def next_status(current: IdentityStatus, event: str) -> IdentityStatus:
    """Return the next identity state or keep the current one when undefined."""
    return IDENTITY_TRANSITIONS.get((current, event), current)


def _reply(text: str) -> dict[str, Any]:
    return {"reply_override": text, "reply_exempt": True}


def _reset_candidates(identity: IdentityState) -> IdentityState:
    return replace(
        identity,
        cedula_candidate=None,
        dob_candidate=None,
        input_retries=0,
    )


def _retry_or_handoff(
    state: VoiceState,
    identity: IdentityState,
    text: str,
) -> dict[str, Any]:
    retries = identity.input_retries + 1
    if retries >= MAX_INPUT_RETRIES:
        return {
            "identity": identity_to_dict(
                replace(identity, input_retries=0, status=IdentityStatus.LOCKED)
            ),
            "locked": True,
            "handoff": {"reason": "identity_retries", "priority": "normal", "target": "300"},
            "reply_override": f"{es_ec.IDENTITY_KEYPAD_HINT} {es_ec.HANDOFF_SENTENCE}",
            "reply_exempt": True,
            "trace_events": [{"identity": {"event": "retries_exhausted", "retries": retries}}],
        }
    return {
        "identity": identity_to_dict(replace(identity, input_retries=retries)),
        **_reply(text),
        "trace_events": [{"identity": {"event": "retry", "retries": retries}}],
    }


def _verified(
    ctx: CallRuntime,
    state: VoiceState,
    identity: IdentityState,
    result: VerifyResult,
    now: Any,
) -> dict[str, Any]:
    patient = result.patient
    notices = list(state.get("notices", []))
    notice = str(state.get("pending_resume_note") or "").strip()
    notices.append(notice or es_ec.IDENTITY_VERIFIED)
    verified = replace(
        identity,
        status=IdentityStatus.VERIFIED,
        patient_id=patient.id if patient is not None else None,
        acting_for=result.acting_for.id if result.acting_for is not None else None,
        verified_at=now,
        last_activity_at=now,
        is_guardian=result.acting_for is not None,
        dob_candidate=None,
        cedula_candidate=None,
        input_retries=0,
        failed_attempts=0,
    )
    if ctx.filter_state is not None and patient is not None:
        ctx.filter_state.allow_owner(patient)
        if result.acting_for is not None:
            ctx.filter_state.allow_owner(result.acting_for)
    return {
        "identity": identity_to_dict(verified),
        "notices": notices,
        "reply_override": None,
        "reply_exempt": False,
        "trace_events": [
            {
                "identity": {
                    "event": "verified",
                    "patient_id": patient.id if patient is not None else None,
                    "acting_for": result.acting_for.id if result.acting_for is not None else None,
                }
            }
        ],
    }


def _locked(identity: IdentityState, now: Any) -> dict[str, Any]:
    locked = replace(
        identity,
        status=IdentityStatus.LOCKED,
        locked_until=now + LOCK_DURATION,
    )
    return {
        "identity": identity_to_dict(locked),
        "locked": True,
        "handoff": {"reason": "identity_lockout", "priority": "normal", "target": "300"},
        "reply_override": es_ec.IDENTITY_LOCKED,
        "reply_exempt": True,
        "trace_events": [{"identity": {"event": "locked"}}],
    }


@traced("identity")
async def identity_node(  # noqa: PLR0911, PLR0912 - D18 state machine
    state: VoiceState, runtime: Runtime[CallRuntime]
) -> dict[str, Any]:
    """Advance the deterministic identity state machine by one caller turn."""
    ctx = require_context(runtime)
    now = ctx.clock.now()
    identity = identity_from_dict(state.get("identity"))
    status = identity.status
    text = str(state.get("turn_text", ""))
    source = str(state.get("turn_source", "text"))

    if status is IdentityStatus.ANONYMOUS:
        started = replace(identity, status=next_status(status, "start"))
        return {
            "identity": identity_to_dict(started),
            **_reply(es_ec.IDENTITY_CEDULA_PROMPT),
            "trace_events": [{"identity": {"event": "start"}}],
        }

    if status is IdentityStatus.COLLECTING_CEDULA:
        digits = extract_cedula(spoken_to_digits(text))
        valid = digits is not None and validate_cedula(
            digits, allow_synthetic=ctx.settings.synthetic_data
        )
        if not valid or digits is None:
            return _retry_or_handoff(state, identity, es_ec.IDENTITY_CEDULA_INVALID)
        candidate = replace(identity, cedula_candidate=digits, input_retries=0)
        if ctx.filter_state is not None:
            ctx.filter_state.add_allowed(digits)
        if source == "dtmf":
            advanced = replace(
                candidate, status=next_status(IdentityStatus.COLLECTING_CEDULA, "dtmf_accepted")
            )
            return {
                "identity": identity_to_dict(advanced),
                **_reply(es_ec.IDENTITY_DOB_PROMPT),
                "trace_events": [{"identity": {"event": "dtmf_accepted"}}],
            }
        advanced = replace(
            candidate, status=next_status(IdentityStatus.COLLECTING_CEDULA, "accepted")
        )
        return {
            "identity": identity_to_dict(advanced),
            **_reply(
                es_ec.IDENTITY_CEDULA_READBACK.format(digits=digits_to_words(digits, group=1))
            ),
            "trace_events": [{"identity": {"event": "cedula_collected"}}],
        }

    if status is IdentityStatus.CONFIRMING_CEDULA:
        confirmation = classify_confirmation(text)
        if confirmation == "yes":
            advanced = replace(identity, status=next_status(status, "yes"), input_retries=0)
            return {
                "identity": identity_to_dict(advanced),
                **_reply(es_ec.IDENTITY_DOB_PROMPT),
                "trace_events": [{"identity": {"event": "cedula_confirmed"}}],
            }
        if confirmation == "no":
            return {
                "identity": identity_to_dict(
                    replace(
                        identity,
                        status=next_status(status, "no"),
                        cedula_candidate=None,
                        input_retries=0,
                    )
                ),
                **_reply(es_ec.IDENTITY_CEDULA_RESTART),
                "trace_events": [{"identity": {"event": "cedula_rejected"}}],
            }
        return _retry_or_handoff(state, identity, es_ec.IDENTITY_CEDULA_RESTART)

    if status is IdentityStatus.COLLECTING_DOB:
        birth_date = parse_spoken_date(text, now.date())
        if birth_date is None or identity.cedula_candidate is None:
            return _retry_or_handoff(state, identity, es_ec.IDENTITY_DOB_INVALID)
        advanced = replace(
            identity,
            status=next_status(status, "accepted"),
            dob_candidate=birth_date.isoformat(),
            input_retries=0,
        )
        return {
            "identity": identity_to_dict(advanced),
            **_reply(es_ec.IDENTITY_DOB_READBACK.format(date=birthdate_to_words(birth_date))),
            "trace_events": [{"identity": {"event": "dob_collected"}}],
        }

    if status is IdentityStatus.CONFIRMING_DOB:
        confirmation = classify_confirmation(text)
        if confirmation == "yes":
            return _confirm_dob(ctx, state, identity, now)
        if confirmation == "no":
            return {
                "identity": identity_to_dict(
                    replace(
                        identity,
                        status=next_status(status, "no"),
                        dob_candidate=None,
                        input_retries=0,
                    )
                ),
                **_reply(es_ec.IDENTITY_DOB_RESTART),
                "trace_events": [{"identity": {"event": "dob_rejected"}}],
            }
        return _retry_or_handoff(state, identity, es_ec.IDENTITY_DOB_RESTART)

    started = replace(identity, status=IdentityStatus.COLLECTING_CEDULA, input_retries=0)
    return {
        "identity": identity_to_dict(started),
        **_reply(es_ec.IDENTITY_CEDULA_PROMPT),
        "trace_events": [{"identity": {"event": "restart"}}],
    }


def _confirm_dob(
    ctx: CallRuntime,
    state: VoiceState,
    identity: IdentityState,
    now: Any,
) -> dict[str, Any]:
    from datetime import date  # noqa: PLC0415 - only needed on this branch

    cedula = identity.cedula_candidate
    dob_text = identity.dob_candidate
    if not cedula or not dob_text:
        return _reset_to_cedula(identity)
    result = ctx.services.identity.verify(
        cedula,
        date.fromisoformat(dob_text),
        now,
        call_id=state.get("call_id"),
    )
    if result.outcome is VerifyOutcome.OK:
        return _verified(ctx, state, identity, result, now)
    if result.outcome is VerifyOutcome.LOCKED:
        return _locked(identity, now)
    return {
        "identity": identity_to_dict(
            _reset_candidates(
                replace(
                    identity,
                    status=IdentityStatus.COLLECTING_CEDULA,
                    failed_attempts=identity.failed_attempts + 1,
                )
            )
        ),
        **_reply(es_ec.IDENTITY_FAILED),
        "trace_events": [{"identity": {"event": "failed"}}],
    }


def _reset_to_cedula(identity: IdentityState) -> dict[str, Any]:
    return {
        "identity": identity_to_dict(
            _reset_candidates(replace(identity, status=IdentityStatus.COLLECTING_CEDULA))
        ),
        **_reply(es_ec.IDENTITY_CEDULA_PROMPT),
        "trace_events": [{"identity": {"event": "missing_candidates"}}],
    }


__all__ = ["IDENTITY_TRANSITIONS", "identity_node", "next_status"]
