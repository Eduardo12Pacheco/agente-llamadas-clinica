"""The catalog of tools the agent may use (S9, CLINIC.md section 6).

Every tool result is tagged with its classification so the policy gate can
strip fields above the session clearance before the model sees them. No tool
returns P3 (clinical) or P4 (internal) data, by construction.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from clinic_voice_agent.domain.models import Classification, Risk

TRUSTED_ARG_NAMES: frozenset[str] = frozenset(
    {"patient_id", "subject_patient_id", "actor", "clearance"}
)
"""Argument names the application supplies; the model may never set them."""


@dataclass(frozen=True, slots=True)
class RateLimit:
    """Maximum accepted calls inside a sliding window."""

    max_calls: int
    window_s: float


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """Everything the policy layer needs to know about one tool."""

    name: str
    purpose: str
    arg_names: frozenset[str]
    required_args: frozenset[str]
    requires_verified: bool
    base_risk: Risk
    requires_readback: bool
    result_tags: Mapping[str, Classification]
    rate_limit: RateLimit | None = None


def _tags(**tags: Classification) -> Mapping[str, Classification]:
    return MappingProxyType(tags)


def _tagmap(tags: Mapping[str, Classification]) -> Mapping[str, Classification]:
    return MappingProxyType(dict(tags))


def _args(*names: str) -> frozenset[str]:
    return frozenset(names)


_DEFAULT_RATE_LIMIT = RateLimit(max_calls=3, window_s=60.0)

TOOL_CATALOG: dict[str, ToolSpec] = {
    "search_knowledge": ToolSpec(
        name="search_knowledge",
        purpose="Search the public clinic knowledge base.",
        arg_names=_args("query"),
        required_args=_args("query"),
        requires_verified=False,
        base_risk=Risk.LOW,
        requires_readback=False,
        result_tags=_tags(text=Classification.P0, sources=Classification.P0),
    ),
    "get_clinic_info": ToolSpec(
        name="get_clinic_info",
        purpose="Return opening hours, branches and public contacts.",
        arg_names=_args("topic"),
        required_args=frozenset(),
        requires_verified=False,
        base_risk=Risk.LOW,
        requires_readback=False,
        result_tags=_tags(
            branches=Classification.P0,
            hours=Classification.P0,
            contacts=Classification.P0,
        ),
    ),
    "list_services": ToolSpec(
        name="list_services",
        purpose="List the services offered by the clinic.",
        arg_names=frozenset(),
        required_args=frozenset(),
        requires_verified=False,
        base_risk=Risk.LOW,
        requires_readback=False,
        result_tags=_tags(services=Classification.P0),
    ),
    "get_price": ToolSpec(
        name="get_price",
        purpose="Return the price of a service.",
        arg_names=_args("service"),
        required_args=_args("service"),
        requires_verified=False,
        base_risk=Risk.LOW,
        requires_readback=False,
        result_tags=_tags(service=Classification.P0, price_cents=Classification.P0),
    ),
    "find_available_slots": ToolSpec(
        name="find_available_slots",
        purpose="Find free appointment slots for a service and date range.",
        arg_names=_args("service", "branch", "date_from", "date_to", "practitioner_id"),
        required_args=_args("service", "date_from", "date_to"),
        requires_verified=False,
        base_risk=Risk.LOW,
        requires_readback=False,
        result_tags=_tagmap(
            {
                "slots": Classification.P0,
                "slot.start_at": Classification.P0,
                "slot.practitioner_id": Classification.P0,
                "slot.branch": Classification.P0,
            }
        ),
    ),
    "verify_identity": ToolSpec(
        name="verify_identity",
        purpose="Verify the caller; implemented by the deterministic identity flow.",
        arg_names=_args("cedula", "birth_date"),
        required_args=_args("cedula", "birth_date"),
        requires_verified=False,
        base_risk=Risk.LOW,
        requires_readback=False,
        result_tags=_tags(status=Classification.P0, patient_id=Classification.P1),
        rate_limit=_DEFAULT_RATE_LIMIT,
    ),
    "register_patient": ToolSpec(
        name="register_patient",
        purpose="Register a new patient with explicit LOPDP consent.",
        arg_names=_args(
            "full_name",
            "cedula",
            "birth_date",
            "phone",
            "email",
            "branch",
            "insurer",
            "consent_lopdp",
            "guardian_name",
            "guardian_cedula",
        ),
        required_args=_args("full_name", "cedula", "birth_date", "phone", "consent_lopdp"),
        requires_verified=False,
        base_risk=Risk.MEDIUM,
        requires_readback=True,
        result_tags=_tags(
            patient_id=Classification.P1,
            full_name=Classification.P1,
            phone=Classification.P1,
            email=Classification.P1,
            branch=Classification.P0,
        ),
    ),
    "get_my_appointments": ToolSpec(
        name="get_my_appointments",
        purpose="List the verified caller's own upcoming appointments.",
        arg_names=frozenset(),
        required_args=frozenset(),
        requires_verified=True,
        base_risk=Risk.MEDIUM,
        requires_readback=False,
        result_tags=_tagmap(
            {
                "appointments": Classification.P2,
                "appointment.start_at": Classification.P2,
                "appointment.service": Classification.P2,
                "appointment.practitioner_id": Classification.P2,
                "appointment.branch": Classification.P2,
                "appointment.status": Classification.P2,
            }
        ),
    ),
    "book_appointment": ToolSpec(
        name="book_appointment",
        purpose="Create an appointment for the verified caller.",
        arg_names=_args("service", "practitioner_id", "branch", "start_at"),
        required_args=_args("service", "branch", "start_at"),
        requires_verified=True,
        base_risk=Risk.MEDIUM,
        requires_readback=True,
        result_tags=_tags(
            appointment_id=Classification.P2,
            start_at=Classification.P2,
            service=Classification.P2,
            practitioner_id=Classification.P2,
            branch=Classification.P2,
            status=Classification.P2,
        ),
    ),
    "reschedule_appointment": ToolSpec(
        name="reschedule_appointment",
        purpose="Move one of the verified caller's appointments.",
        arg_names=_args("appointment_id", "start_at", "practitioner_id"),
        required_args=_args("appointment_id", "start_at"),
        requires_verified=True,
        base_risk=Risk.MEDIUM,
        requires_readback=True,
        result_tags=_tags(
            appointment_id=Classification.P2,
            start_at=Classification.P2,
            service=Classification.P2,
            practitioner_id=Classification.P2,
            branch=Classification.P2,
            status=Classification.P2,
        ),
    ),
    "cancel_appointment": ToolSpec(
        name="cancel_appointment",
        purpose="Cancel one of the verified caller's appointments.",
        arg_names=_args("appointment_id", "reason"),
        required_args=_args("appointment_id"),
        requires_verified=True,
        base_risk=Risk.MEDIUM,
        requires_readback=True,
        result_tags=_tags(
            appointment_id=Classification.P2,
            status=Classification.P2,
            cancelled_at=Classification.P2,
        ),
    ),
    "request_human": ToolSpec(
        name="request_human",
        purpose="Hand the conversation to a human receptionist.",
        arg_names=_args("reason"),
        required_args=_args("reason"),
        requires_verified=False,
        base_risk=Risk.LOW,
        requires_readback=False,
        result_tags=_tags(ticket_id=Classification.P0, priority=Classification.P0),
    ),
    "report_emergency": ToolSpec(
        name="report_emergency",
        purpose="Start the emergency protocol and hand off immediately.",
        arg_names=_args("description"),
        required_args=frozenset(),
        requires_verified=False,
        base_risk=Risk.PRIORITY,
        requires_readback=False,
        result_tags=_tags(
            protocol=Classification.P0,
            escalated=Classification.P0,
            target=Classification.P0,
            ticket_id=Classification.P0,
        ),
    ),
}


def max_result_classification(tool: ToolSpec) -> Classification:
    """Return the highest classification any field of ``tool`` can return."""
    return max(tool.result_tags.values(), default=Classification.P0)
