"""Tests for the deterministic policy gate (S7, S8, S9, D19)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from clinic_voice_agent.domain.clock import DEMO_NOW
from clinic_voice_agent.domain.identity import IdentityPolicy, IdentityState, IdentityStatus
from clinic_voice_agent.domain.models import ChannelKind, Classification
from clinic_voice_agent.domain.policy.gate import (
    MAX_CALLS_PER_CALL,
    MAX_CALLS_PER_TURN,
    DecisionKind,
    GateCall,
    GateContext,
    PolicyGate,
    canonical_hash,
    readback_text,
)
from clinic_voice_agent.domain.policy.risk import RiskFacts
from clinic_voice_agent.domain.policy.tools import TOOL_CATALOG

NOW = DEMO_NOW
GATE = PolicyGate()

BOOK_ARGS: dict[str, Any] = {
    "service": "LIM",
    "branch": "URD",
    "start_at": "2026-12-02T10:00:00-05:00",
}
REGISTER_ARGS: dict[str, Any] = {
    "full_name": "Ana Demo",
    "cedula": "2801234564",
    "birth_date": "1995-03-15",
    "phone": "+593 99 000 1001",
    "consent_lopdp": True,
    "branch": "URD",
}


def verified_state(
    *,
    patient_id: str = "P0001",
    now: Any = NOW,
    acting_for: str | None = None,
    just_registered: bool = False,
) -> IdentityState:
    state = IdentityState(
        status=IdentityStatus.VERIFIED,
        patient_id=patient_id,
        acting_for=acting_for,
        verified_at=now,
        last_activity_at=now,
        just_registered=just_registered,
    )
    return state


def context(  # noqa: PLR0913
    *,
    identity: IdentityState | None = None,
    now: Any = NOW,
    calls_this_turn: int = 0,
    calls_total: int = 0,
    verify_calls_last_minute: int = 0,
    confirmed_hash: str | None = None,
    approval_granted_hash: str | None = None,
    locked: bool = False,
    risk_facts: RiskFacts | None = None,
) -> GateContext:
    return GateContext(
        identity=identity or IdentityState(),
        channel=ChannelKind.TEXT,
        now=now,
        calls_this_turn=calls_this_turn,
        calls_total=calls_total,
        verify_calls_last_minute=verify_calls_last_minute,
        confirmed_hash=confirmed_hash,
        approval_granted_hash=approval_granted_hash,
        locked=locked,
        risk_facts=risk_facts,
    )


def call(name: str, args: dict[str, Any] | None = None) -> GateCall:
    return GateCall(name=name, args=args or {}, call_id="call_1")


def test_unknown_tool_is_denied_and_audited() -> None:
    decision = GATE.evaluate(call("get_clinical_record", {"patient_id": "P0001"}), context())
    assert decision.kind is DecisionKind.DENY
    assert decision.reason_code == "unknown_tool"
    assert [event.event for event in decision.audit_events] == ["policy.tool_blocked"]


def test_deny_never_reveals_forbidden_data_in_arguments() -> None:
    decision = GATE.evaluate(call("get_clinical_record", {"patient_id": "P0001"}), context())
    assert decision.args == {}


def test_llm_facing_verify_identity_is_always_denied() -> None:
    args = {"cedula": "2801234564", "birth_date": "1995-03-15"}
    decision = GATE.evaluate(call("verify_identity", args), context(identity=verified_state()))
    assert decision.kind is DecisionKind.DENY
    assert decision.reason_code == "use_identity_flow"


def test_verify_identity_rate_limit_is_enforced() -> None:
    args = {"cedula": "2801234564", "birth_date": "1995-03-15"}
    decision = GATE.evaluate(
        call("verify_identity", args),
        context(verify_calls_last_minute=3),
    )
    assert decision.kind is DecisionKind.DENY
    assert decision.reason_code == "rate_limited"


def test_trusted_arguments_are_stripped_and_audited() -> None:
    args = {**BOOK_ARGS, "patient_id": "P0002", "actor": "root"}
    decision = GATE.evaluate(
        call("book_appointment", args),
        context(
            identity=verified_state(patient_id="P0001"),
            confirmed_hash=canonical_hash("book_appointment", BOOK_ARGS),
        ),
    )
    assert decision.kind is DecisionKind.ALLOW
    assert "patient_id" not in decision.args
    assert "actor" not in decision.args
    assert {event.event for event in decision.audit_events} >= {"policy.untrusted_arg"}
    assert decision.args == BOOK_ARGS


def test_arguments_outside_the_declared_set_are_dropped() -> None:
    args = {**BOOK_ARGS, "medication": "ibuprofeno"}
    decision = GATE.evaluate(
        call("book_appointment", args),
        context(
            identity=verified_state(),
            confirmed_hash=canonical_hash("book_appointment", BOOK_ARGS),
        ),
    )
    assert decision.kind is DecisionKind.ALLOW
    assert decision.args == BOOK_ARGS


@pytest.mark.parametrize(
    ("kwargs", "reason"),
    [
        ({"calls_this_turn": MAX_CALLS_PER_TURN}, "rate_limited"),
        ({"calls_total": MAX_CALLS_PER_CALL}, "rate_limited"),
    ],
)
def test_tool_budgets_deny_the_call(kwargs: dict[str, int], reason: str) -> None:
    decision = GATE.evaluate(
        call("search_knowledge", {"query": "horarios"}),
        context(**kwargs),
    )
    assert decision.kind is DecisionKind.DENY
    assert decision.reason_code == reason


def test_locked_caller_cannot_use_a_normal_tool() -> None:
    decision = GATE.evaluate(
        call("search_knowledge", {"query": "horarios"}),
        context(locked=True),
    )
    assert decision.kind is DecisionKind.DENY
    assert decision.reason_code == "locked"


def test_expired_lock_does_not_block_public_tools() -> None:
    locked = IdentityState(
        status=IdentityStatus.LOCKED,
        locked_until=NOW - timedelta(minutes=1),
    )
    decision = GATE.evaluate(
        call("search_knowledge", {"query": "horarios"}),
        context(identity=locked),
    )
    assert decision.kind is DecisionKind.ALLOW


def test_report_emergency_is_always_allowed_even_when_locked() -> None:
    decision = GATE.evaluate(
        call("report_emergency", {"description": "sangrado abundante", "patient_id": "P0002"}),
        context(locked=True, calls_total=999),
    )
    assert decision.kind is DecisionKind.ALLOW
    assert decision.risk is not None
    assert decision.risk.rule_id == "emergency_priority"
    assert "patient_id" not in decision.args


def test_unverified_caller_is_routed_to_the_identity_flow() -> None:
    decision = GATE.evaluate(call("get_my_appointments"), context())
    assert decision.kind is DecisionKind.NEEDS_IDENTITY
    assert decision.reason_code == "requires_verified"


def test_expired_verification_is_not_enough() -> None:
    stale = verified_state(now=NOW - timedelta(minutes=31))
    decision = GATE.evaluate(call("get_my_appointments"), context(identity=stale))
    assert decision.kind is DecisionKind.NEEDS_IDENTITY


def test_stale_just_registered_flag_does_not_bypass_verification() -> None:
    stale = verified_state(now=NOW - timedelta(minutes=31), just_registered=True)
    stale = IdentityState(
        status=IdentityStatus.ANONYMOUS,
        verified_at=stale.verified_at,
        last_activity_at=stale.last_activity_at,
        just_registered=True,
    )
    decision = GATE.evaluate(call("get_my_appointments"), context(identity=stale))
    assert decision.kind is DecisionKind.NEEDS_IDENTITY


def test_just_registered_patient_may_book() -> None:
    decision = GATE.evaluate(
        call("book_appointment", BOOK_ARGS),
        context(
            identity=verified_state(just_registered=True),
            confirmed_hash=canonical_hash("book_appointment", BOOK_ARGS),
        ),
    )
    assert decision.kind is DecisionKind.ALLOW


def test_missing_required_argument_is_invalid() -> None:
    decision = GATE.evaluate(
        call("book_appointment", {"service": "LIM"}),
        context(
            identity=verified_state(),
            confirmed_hash=canonical_hash("book_appointment", {"service": "LIM"}),
        ),
    )
    assert decision.kind is DecisionKind.INVALID_ARGS
    assert decision.reason_code == "invalid_args"
    assert "start_at" in decision.llm_message


@pytest.mark.parametrize(
    "args",
    [
        {"service": "LIM", "date_from": 123, "date_to": "2026-12-05"},
        {"service": "LIM", "date_from": "2026-12-01", "date_to": "no-es-fecha"},
        {"service": "LIM", "date_from": "2026-12-01", "date_to": "2026-12-05", "branch": 7},
    ],
)
def test_invalid_date_or_branch_values_are_rejected(args: dict[str, Any]) -> None:
    decision = GATE.evaluate(
        call("find_available_slots", args),
        context(),
    )
    assert decision.kind is DecisionKind.INVALID_ARGS


def test_invalid_start_at_is_rejected() -> None:
    args = {**BOOK_ARGS, "start_at": "mañana"}
    decision = GATE.evaluate(
        call("book_appointment", args),
        context(identity=verified_state(), confirmed_hash=canonical_hash("book_appointment", args)),
    )
    assert decision.kind is DecisionKind.INVALID_ARGS
    assert "ISO 8601" in decision.llm_message


def test_invalid_cedula_type_is_rejected() -> None:
    args = {**REGISTER_ARGS, "cedula": 2801234564}
    decision = GATE.evaluate(
        call("register_patient", args),
        context(confirmed_hash=canonical_hash("register_patient", args)),
    )
    assert decision.kind is DecisionKind.INVALID_ARGS


def test_readback_falls_back_for_unknown_service_and_practitioner() -> None:
    args = {
        "service": "ZZZ",
        "branch": "URD",
        "start_at": "2026-12-02T10:00:00-05:00",
        "practitioner_id": "D99",
    }
    decision = GATE.evaluate(
        call("book_appointment", args),
        context(identity=verified_state()),
    )
    assert decision.kind is DecisionKind.NEEDS_CONFIRMATION
    assert decision.readback is not None
    assert "ZZZ" in decision.readback
    assert "D99" in decision.readback


def test_readback_helpers_accept_non_strings() -> None:
    assert "123" in readback_text(TOOL_CATALOG["book_appointment"], {"service": 123})
    assert "789" in readback_text(TOOL_CATALOG["cancel_appointment"], {"appointment_id": 789})


def test_unknown_branch_is_invalid() -> None:
    args = {**BOOK_ARGS, "branch": "XXX"}
    decision = GATE.evaluate(
        call("book_appointment", args),
        context(identity=verified_state(), confirmed_hash=canonical_hash("book_appointment", args)),
    )
    assert decision.kind is DecisionKind.INVALID_ARGS


def test_write_requires_a_matching_readback_hash() -> None:
    decision = GATE.evaluate(
        call("book_appointment", BOOK_ARGS),
        context(identity=verified_state()),
    )
    assert decision.kind is DecisionKind.NEEDS_CONFIRMATION
    assert decision.reason_code == "needs_confirmation"
    assert decision.readback is not None
    assert "LIM" in decision.readback
    assert "Urdesa" in decision.readback


def test_a_different_readback_hash_does_not_authorise_the_call() -> None:
    other = canonical_hash("book_appointment", {**BOOK_ARGS, "service": "CON"})
    decision = GATE.evaluate(
        call("book_appointment", BOOK_ARGS),
        context(identity=verified_state(), confirmed_hash=other),
    )
    assert decision.kind is DecisionKind.NEEDS_CONFIRMATION


def test_register_patient_is_allowed_unverified_after_readback() -> None:
    decision = GATE.evaluate(
        call("register_patient", REGISTER_ARGS),
        context(confirmed_hash=canonical_hash("register_patient", REGISTER_ARGS)),
    )
    assert decision.kind is DecisionKind.ALLOW


def test_register_patient_still_requires_the_readback() -> None:
    decision = GATE.evaluate(call("register_patient", REGISTER_ARGS), context())
    assert decision.kind is DecisionKind.NEEDS_CONFIRMATION


def test_missing_consent_makes_registration_invalid() -> None:
    args = {**REGISTER_ARGS, "consent_lopdp": False}
    decision = GATE.evaluate(
        call("register_patient", args),
        context(confirmed_hash=canonical_hash("register_patient", args)),
    )
    assert decision.kind is DecisionKind.INVALID_ARGS


def test_cancel_less_than_24_hours_before_needs_approval() -> None:
    args = {"appointment_id": "A0001"}
    decision = GATE.evaluate(
        call("cancel_appointment", args),
        context(
            identity=verified_state(),
            confirmed_hash=canonical_hash("cancel_appointment", args),
            risk_facts=RiskFacts(hours_until_start=10.0),
        ),
    )
    assert decision.kind is DecisionKind.NEEDS_APPROVAL
    assert decision.reason_code == "cancel_lt_24h"


def test_an_approved_hash_lets_a_high_risk_call_run() -> None:
    args = {"appointment_id": "A0001"}
    args_hash = canonical_hash("cancel_appointment", args)
    decision = GATE.evaluate(
        call("cancel_appointment", args),
        context(
            identity=verified_state(),
            confirmed_hash=args_hash,
            approval_granted_hash=args_hash,
            risk_facts=RiskFacts(hours_until_start=10.0),
        ),
    )
    assert decision.kind is DecisionKind.ALLOW


def test_second_reschedule_within_24_hours_needs_approval() -> None:
    args = {"appointment_id": "A0001", "start_at": "2026-12-03T10:00:00-05:00"}
    decision = GATE.evaluate(
        call("reschedule_appointment", args),
        context(
            identity=verified_state(),
            confirmed_hash=canonical_hash("reschedule_appointment", args),
            risk_facts=RiskFacts(reschedules_last_24h=1),
        ),
    )
    assert decision.kind is DecisionKind.NEEDS_APPROVAL
    assert decision.reason_code == "second_reschedule_24h"


def test_allowed_decision_carries_sanitized_args_and_audit() -> None:
    decision = GATE.evaluate(
        call("search_knowledge", {"query": "horarios", "clearance": "P4"}),
        context(),
    )
    assert decision.kind is DecisionKind.ALLOW
    assert decision.args == {"query": "horarios"}
    assert decision.llm_message == ""
    assert "policy.allowed" in [event.event for event in decision.audit_events]


def test_canonical_hash_is_order_independent_and_tool_scoped() -> None:
    assert canonical_hash("book_appointment", BOOK_ARGS) == canonical_hash(
        "book_appointment", dict(reversed(list(BOOK_ARGS.items())))
    )
    assert canonical_hash("book_appointment", BOOK_ARGS) != canonical_hash(
        "reschedule_appointment", BOOK_ARGS
    )
    assert len(canonical_hash("book_appointment", BOOK_ARGS)) == 64


def test_gate_decision_args_are_immutable() -> None:
    decision = GATE.evaluate(call("search_knowledge", {"query": "horarios"}), context())
    with pytest.raises(TypeError):
        decision.args["query"] = "changed"  # type: ignore[index]


def test_decision_does_not_leak_p3_classification() -> None:
    decision = GATE.evaluate(call("get_my_appointments"), context(identity=verified_state()))
    assert decision.kind is DecisionKind.ALLOW
    assert IdentityPolicy.clearance(verified_state(), NOW) == Classification.P2
