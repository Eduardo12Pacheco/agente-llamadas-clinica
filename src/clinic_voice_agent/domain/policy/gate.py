"""Deterministic policy gate every tool call must cross (S7, S8, S9, D19).

The gate is pure: it receives a call plus the current context and returns a
``Decision``. The application writes the audit events and executes the call
only when ``Decision.kind`` is ``allow``.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Any

from clinic_voice_agent.domain.cedula import normalize_cedula
from clinic_voice_agent.domain.clinic import BRANCHES, PRACTITIONERS, SERVICES
from clinic_voice_agent.domain.identity import VERIFICATION_TTL, IdentityPolicy, IdentityState
from clinic_voice_agent.domain.models import ChannelKind
from clinic_voice_agent.domain.policy.risk import RiskAssessment, RiskFacts, assess_risk
from clinic_voice_agent.domain.policy.tools import (
    TOOL_CATALOG,
    TRUSTED_ARG_NAMES,
    ToolSpec,
)

MAX_CALLS_PER_TURN = 12
MAX_CALLS_PER_CALL = 60
_CEDULA_LENGTH = 10

_STRING_ARGS = frozenset(
    {"query", "service", "appointment_id", "full_name", "phone", "reason", "description"}
)
_BRANCH_ARGS = frozenset({"branch"})
_DATE_ARGS = frozenset({"birth_date", "date_from", "date_to"})
_DATETIME_ARGS = frozenset({"start_at"})


class DecisionKind(StrEnum):
    """Outcome of evaluating one tool call."""

    ALLOW = "allow"
    DENY = "deny"
    NEEDS_IDENTITY = "needs_identity"
    NEEDS_CONFIRMATION = "needs_confirmation"
    NEEDS_APPROVAL = "needs_approval"
    INVALID_ARGS = "invalid_args"


@dataclass(frozen=True, slots=True)
class AuditSpec:
    """Audit event the application must persist for a decision."""

    event: str
    data: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))


@dataclass(frozen=True, slots=True)
class GateCall:
    """One tool call requested by the model."""

    name: str
    args: Mapping[str, Any]
    call_id: str = ""


@dataclass(frozen=True, slots=True)
class GateContext:
    """Everything the gate needs about the current call and session."""

    identity: IdentityState
    channel: ChannelKind
    now: datetime
    calls_this_turn: int = 0
    calls_total: int = 0
    verify_calls_last_minute: int = 0
    confirmed_hash: str | None = None
    approval_granted_hash: str | None = None
    locked: bool = False
    risk_facts: RiskFacts | None = None


@dataclass(frozen=True, slots=True)
class Decision:
    """Sanitised, auditable outcome of evaluating a tool call."""

    kind: DecisionKind
    reason_code: str
    llm_message: str
    args: Mapping[str, Any]
    audit_events: tuple[AuditSpec, ...] = ()
    risk: RiskAssessment | None = None
    readback: str | None = None


def _audit(event: str, **data: Any) -> AuditSpec:
    return AuditSpec(event=event, data=MappingProxyType(dict(data)))


def canonical_hash(tool: str | ToolSpec, args: Mapping[str, Any]) -> str:
    """Return the canonical hash used for read-back and approval matching."""
    name = tool.name if isinstance(tool, ToolSpec) else tool
    payload = {"tool": name, "args": dict(args)}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode()).hexdigest()


def sanitize_args(
    spec: ToolSpec, args: Mapping[str, Any]
) -> tuple[dict[str, Any], tuple[AuditSpec, ...]]:
    """Drop unknown and model-supplied trusted arguments, auditing each one."""
    cleaned: dict[str, Any] = {}
    events: list[AuditSpec] = []
    for raw_key, value in args.items():
        key = str(raw_key)
        if key in TRUSTED_ARG_NAMES:
            events.append(_audit("policy.untrusted_arg", tool=spec.name, argument=key))
            continue
        if key not in spec.arg_names:
            events.append(_audit("policy.unknown_arg", tool=spec.name, argument=key))
            continue
        cleaned[key] = value
    return cleaned, tuple(events)


def _is_non_empty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _valid_date(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _valid_datetime(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return False
    return True


def _valid_cedula(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    digits = normalize_cedula(value)
    return len(digits) == _CEDULA_LENGTH and digits.isdigit()


def validate_args(  # noqa: PLR0911
    spec: ToolSpec, args: Mapping[str, Any]
) -> str | None:
    """Validate sanitised arguments; return a model-facing error or ``None``."""
    missing = sorted(
        name
        for name in spec.required_args
        if name not in args or args[name] is None or args[name] == ""
    )
    if missing:
        return f"Faltan argumentos obligatorios: {', '.join(missing)}."

    for name, value in args.items():
        if name in _STRING_ARGS and value is not None and not _is_non_empty_string(value):
            return f"El argumento {name} debe ser un texto no vacío."
        if name in _BRANCH_ARGS and value not in BRANCHES:
            return f"La sede {value!r} no existe."
        if name in _DATE_ARGS and not _valid_date(value):
            return f"La fecha {value!r} no es válida (use AAAA-MM-DD)."
        if name in _DATETIME_ARGS and not _valid_datetime(value):
            return f"La fecha y hora {value!r} no es válida (use ISO 8601)."
        if name == "cedula" and not _valid_cedula(value):
            return "La cédula debe tener 10 dígitos."
        if name == "consent_lopdp" and value is not True:
            return "El registro requiere consentimiento LOPDP explícito."
    return None


def _service_label(code: Any) -> str:
    if isinstance(code, str):
        service = SERVICES.get(code.upper())
        if service is not None:
            return f"{service.name} ({service.code})"
        return code
    return str(code)


def _branch_label(code: Any) -> str:
    if isinstance(code, str) and code in BRANCHES:
        return BRANCHES[code].name
    return str(code)


def _practitioner_label(practitioner_id: Any) -> str | None:
    if not isinstance(practitioner_id, str):
        return None
    practitioner = PRACTITIONERS.get(practitioner_id)
    return practitioner.name if practitioner is not None else practitioner_id


def readback_text(spec: ToolSpec, args: Mapping[str, Any]) -> str:
    """Build the deterministic Spanish read-back for a write operation.

    Numbers and dates are kept in their canonical form here; the speech
    toolkit verbalizes them when the sentence is spoken (T4/T9).
    """
    if spec.name == "book_appointment":
        practitioner = _practitioner_label(args.get("practitioner_id"))
        with_practitioner = f" con {practitioner}" if practitioner else ""
        return (
            f"Agendar {_service_label(args.get('service'))} para el "
            f"{args.get('start_at')} en la sede {_branch_label(args.get('branch'))}"
            f"{with_practitioner}."
        )
    if spec.name == "reschedule_appointment":
        return f"Reprogramar la cita {args.get('appointment_id')} para el {args.get('start_at')}."
    if spec.name == "cancel_appointment":
        return f"Cancelar la cita {args.get('appointment_id')}."
    if spec.name == "register_patient":
        return (
            f"Registrar a {args.get('full_name')} con cédula {args.get('cedula')} "
            f"y teléfono {args.get('phone')}."
        )
    return f"Ejecutar {spec.name} con los datos confirmados."


def _deny(
    reason: str,
    *,
    args: Mapping[str, Any] | None = None,
    events: tuple[AuditSpec, ...] = (),
    message: str | None = None,
) -> Decision:
    return Decision(
        kind=DecisionKind.DENY,
        reason_code=reason,
        llm_message=message if message is not None else f"Acción no permitida: {reason}",
        args=MappingProxyType(dict(args or {})),
        audit_events=events,
    )


class PolicyGate:
    """Evaluate tool calls in the exact order of D19."""

    def evaluate(  # noqa: PLR0911
        self, call: GateCall, ctx: GateContext
    ) -> Decision:
        """Return the decision for ``call`` under ``ctx``; never raises."""
        spec = TOOL_CATALOG.get(call.name)
        if spec is None:
            return _deny(
                "unknown_tool",
                events=(_audit("policy.tool_blocked", tool=call.name, reason="unknown_tool"),),
            )

        args, events = sanitize_args(spec, call.args)
        immutable_args = MappingProxyType(dict(args))

        if spec.name == "report_emergency":
            risk = assess_risk(spec, args, ctx.risk_facts)
            return Decision(
                kind=DecisionKind.ALLOW,
                reason_code="emergency_allowed",
                llm_message="",
                args=immutable_args,
                audit_events=(
                    *events,
                    _audit(
                        "policy.allowed",
                        tool=spec.name,
                        rule=risk.rule_id,
                        risk=risk.level,
                        args_hash=canonical_hash(spec, args),
                    ),
                ),
                risk=risk,
            )

        if ctx.calls_this_turn >= MAX_CALLS_PER_TURN:
            return self._budget_denied(call, args, events, "turn_budget", ctx.calls_this_turn)
        if ctx.calls_total >= MAX_CALLS_PER_CALL:
            return self._budget_denied(call, args, events, "call_budget", ctx.calls_total)
        if (
            spec.rate_limit is not None
            and ctx.verify_calls_last_minute >= spec.rate_limit.max_calls
        ):
            return self._budget_denied(
                call, args, events, "tool_rate_limit", ctx.verify_calls_last_minute
            )

        if spec.name == "verify_identity":
            return _deny(
                "use_identity_flow",
                args=args,
                events=(
                    *events,
                    _audit("policy.tool_blocked", tool=spec.name, reason="use_identity_flow"),
                ),
                message=(
                    "La verificación la realiza el flujo determinista de identidad; "
                    "no llames a esta herramienta."
                ),
            )

        if ctx.locked or IdentityPolicy.is_locked(ctx.identity, ctx.now):
            return _deny(
                "locked",
                args=args,
                events=(
                    *events,
                    _audit("policy.locked", tool=spec.name, reason="identity_locked"),
                ),
                message="La sesión está bloqueada; derive a una persona de recepción.",
            )

        if spec.requires_verified and not self._verified(ctx):
            return Decision(
                kind=DecisionKind.NEEDS_IDENTITY,
                reason_code="requires_verified",
                llm_message=(
                    "Primero debe verificar la identidad del paciente con el flujo "
                    "determinista; no pida la cédula usted mismo."
                ),
                args=immutable_args,
                audit_events=(
                    *events,
                    _audit("policy.needs_identity", tool=spec.name),
                ),
            )

        validation_error = validate_args(spec, args)
        if validation_error is not None:
            return Decision(
                kind=DecisionKind.INVALID_ARGS,
                reason_code="invalid_args",
                llm_message=validation_error,
                args=immutable_args,
                audit_events=(
                    *events,
                    _audit("policy.invalid_args", tool=spec.name, detail=validation_error),
                ),
            )

        args_hash = canonical_hash(spec, args)
        if spec.requires_readback and ctx.confirmed_hash != args_hash:
            readback = readback_text(spec, args)
            return Decision(
                kind=DecisionKind.NEEDS_CONFIRMATION,
                reason_code="needs_confirmation",
                llm_message=(
                    "Confirme con el paciente los datos leídos en voz alta antes de "
                    "ejecutar esta acción."
                ),
                args=immutable_args,
                audit_events=(
                    *events,
                    _audit("policy.needs_confirmation", tool=spec.name, args_hash=args_hash),
                ),
                readback=readback,
            )

        risk = assess_risk(spec, args, ctx.risk_facts)
        if risk.requires_approval and ctx.approval_granted_hash != args_hash:
            return Decision(
                kind=DecisionKind.NEEDS_APPROVAL,
                reason_code=risk.rule_id,
                llm_message="La acción requiere la aprobación de recepción.",
                args=immutable_args,
                audit_events=(
                    *events,
                    _audit(
                        "policy.needs_approval",
                        tool=spec.name,
                        rule=risk.rule_id,
                        args_hash=args_hash,
                    ),
                ),
                risk=risk,
                readback=readback_text(spec, args),
            )

        return Decision(
            kind=DecisionKind.ALLOW,
            reason_code="allowed",
            llm_message="",
            args=immutable_args,
            audit_events=(
                *events,
                _audit(
                    "policy.allowed",
                    tool=spec.name,
                    rule=risk.rule_id,
                    risk=risk.level,
                    args_hash=args_hash,
                ),
            ),
            risk=risk,
        )

    @staticmethod
    def _verified(ctx: GateContext) -> bool:
        if IdentityPolicy.is_verified(ctx.identity, ctx.now):
            return True
        if not ctx.identity.just_registered:
            return False
        reference = ctx.identity.last_activity_at or ctx.identity.verified_at
        return reference is not None and ctx.now - reference < VERIFICATION_TTL

    @staticmethod
    def _budget_denied(
        call: GateCall,
        args: Mapping[str, Any],
        events: tuple[AuditSpec, ...],
        reason: str,
        used: int,
    ) -> Decision:
        return _deny(
            "rate_limited",
            args=args,
            events=(
                *events,
                _audit("policy.rate_limited", tool=call.name, reason=reason, used=used),
            ),
            message="Se alcanzó el límite de acciones de esta llamada.",
        )


__all__ = [
    "MAX_CALLS_PER_CALL",
    "MAX_CALLS_PER_TURN",
    "AuditSpec",
    "Decision",
    "DecisionKind",
    "GateCall",
    "GateContext",
    "PolicyGate",
    "canonical_hash",
    "readback_text",
    "sanitize_args",
    "validate_args",
]
