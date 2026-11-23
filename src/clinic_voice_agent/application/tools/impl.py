"""Tool implementations executed after the policy gate (S8, S9, T7)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from types import MappingProxyType
from typing import Any

from clinic_voice_agent.application.ports import KnowledgeSearchPort
from clinic_voice_agent.application.services import ServiceBundle
from clinic_voice_agent.application.services.booking import (
    AppointmentNotFound,
    BookingError,
    NotOwner,
    ServiceRuleViolation,
)
from clinic_voice_agent.application.services.handoff import HandoffError
from clinic_voice_agent.application.services.patients import PatientRegistrationError
from clinic_voice_agent.application.services.summary import CallSummaryInput, build_summary
from clinic_voice_agent.application.tools.catalog import ToolExecutionError
from clinic_voice_agent.domain.clinic import (
    BRANCHES,
    CLINIC_EMAIL,
    CLINIC_PHONE,
    CLINIC_WEBSITE,
    CLINIC_WHATSAPP,
    EMERGENCY_PHONE,
    OPENING_HOURS,
    PRACTITIONERS,
    SERVICES,
    resolve_service,
)
from clinic_voice_agent.domain.models import Classification
from clinic_voice_agent.domain.policy.gate import GateCall
from clinic_voice_agent.domain.policy.tools import TOOL_CATALOG
from clinic_voice_agent.domain.speech.datetime_es import weekday_name
from clinic_voice_agent.locale import es_ec


@dataclass(frozen=True, slots=True)
class ToolContext:
    """Server-supplied context; never built from model arguments."""

    subject_patient_id: str | None
    call_id: str
    now: datetime
    verified: bool = False
    intent: str | None = None
    tools_used: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ToolResult:
    """A tool payload plus the classification tag of every top-level field."""

    data: Mapping[str, Any]
    tags: Mapping[str, Classification] = field(default_factory=lambda: MappingProxyType({}))


class ToolExecutor:
    """Dispatch a gated tool call to the application service that owns it."""

    def __init__(self, services: ServiceBundle, *, kb: KnowledgeSearchPort | None = None) -> None:
        self._services = services
        self._kb = kb

    async def run(self, call: GateCall, ctx: ToolContext) -> ToolResult:
        """Execute one already-allowed call; raise ``ToolExecutionError`` on bad input."""
        spec = TOOL_CATALOG.get(call.name)
        if spec is None:
            raise ToolExecutionError(f"unknown tool: {call.name}")
        try:
            data = await self._dispatch(call.name, call.args, ctx)
        except ToolExecutionError:
            raise
        except (
            BookingError,
            AppointmentNotFound,
            NotOwner,
            ServiceRuleViolation,
            PatientRegistrationError,
            HandoffError,
            ValueError,
        ) as error:
            raise ToolExecutionError(str(error)) from error
        return ToolResult(data=MappingProxyType(dict(data)), tags=spec.result_tags)

    async def _dispatch(  # noqa: PLR0911, PLR0912 - one branch per catalogue tool
        self, name: str, args: Mapping[str, Any], ctx: ToolContext
    ) -> dict[str, Any]:
        if name == "search_knowledge":
            return await self._search_knowledge(args)
        if name == "get_clinic_info":
            return self._clinic_info()
        if name == "list_services":
            return self._list_services()
        if name == "get_price":
            return self._get_price(args)
        if name == "find_available_slots":
            return self._find_slots(args, ctx)
        if name == "verify_identity":
            return self._verify_identity(args, ctx)
        if name == "register_patient":
            return self._register_patient(args, ctx)
        if name == "get_my_appointments":
            return self._my_appointments(ctx)
        if name == "book_appointment":
            return self._book(args, ctx)
        if name == "reschedule_appointment":
            return self._reschedule(args, ctx)
        if name == "cancel_appointment":
            return self._cancel(args, ctx)
        if name == "request_human":
            return self._request_human(args, ctx)
        if name == "report_emergency":
            return self._report_emergency(args, ctx)
        raise ToolExecutionError(f"unknown tool: {name}")

    async def _search_knowledge(self, args: Mapping[str, Any]) -> dict[str, Any]:
        if self._kb is None:
            raise ToolExecutionError("knowledge search is not configured")
        hits = await self._kb.search(str(args.get("query", "")), k=4)
        return {
            "text": "\n\n".join(hit.text for hit in hits),
            "sources": [
                {"doc_id": hit.doc_id, "title": hit.title, "heading": hit.heading} for hit in hits
            ],
        }

    def _clinic_info(self) -> dict[str, Any]:
        return {
            "branches": [
                {"code": code, "name": branch.name, "address": branch.address}
                for code, branch in BRANCHES.items()
            ],
            "hours": {
                weekday_name(date(2026, 11, 30) + timedelta(days=day)): {
                    "opens": window.start.strftime("%H:%M"),
                    "closes": window.end.strftime("%H:%M"),
                }
                for day, window in OPENING_HOURS.items()
            },
            "contacts": {
                "phone": CLINIC_PHONE,
                "whatsapp": CLINIC_WHATSAPP,
                "email": CLINIC_EMAIL,
                "website": CLINIC_WEBSITE,
                "emergency": EMERGENCY_PHONE,
            },
        }

    def _list_services(self) -> dict[str, Any]:
        return {
            "services": [
                {
                    "code": service.code,
                    "name": service.name,
                    "duration_min": service.duration_min,
                    "price_cents": service.price_cents,
                }
                for service in SERVICES.values()
            ]
        }

    def _get_price(self, args: Mapping[str, Any]) -> dict[str, Any]:
        resolved = resolve_service(str(args.get("service", "")))
        if resolved is None:
            raise ToolExecutionError(es_ec.ERROR_UNKNOWN_SERVICE)
        if isinstance(resolved, list):
            resolved = resolved[0]
        return {"service": resolved.name, "price_cents": resolved.price_cents}

    def _find_slots(self, args: Mapping[str, Any], ctx: ToolContext) -> dict[str, Any]:
        date_from = _parse_date(str(args["date_from"]))
        date_to = _parse_date(str(args["date_to"]))
        slots = self._services.scheduling.find_slots(
            service=str(args["service"]),
            branch=_optional(args.get("branch")),
            date_from=date_from,
            date_to=date_to,
            practitioner=_optional(args.get("practitioner_id")),
            now=ctx.now,
        )
        return {
            "slots": [
                {
                    "slot_id": slot.slot_id,
                    "start_at": slot.start.isoformat(),
                    "practitioner_id": slot.practitioner_id,
                    "practitioner_name": slot.practitioner_name,
                    "branch": slot.branch,
                    "spoken": slot.spoken,
                }
                for slot in slots
            ]
        }

    def _verify_identity(self, args: Mapping[str, Any], ctx: ToolContext) -> dict[str, Any]:
        result = self._services.identity.verify(
            str(args["cedula"]),
            _parse_date(str(args["birth_date"])),
            ctx.now,
            call_id=ctx.call_id,
        )
        return {
            "status": result.outcome.value,
            "patient_id": result.patient.id if result.patient is not None else None,
        }

    def _register_patient(self, args: Mapping[str, Any], ctx: ToolContext) -> dict[str, Any]:
        patient = self._services.registration.register(
            full_name=str(args["full_name"]),
            cedula=str(args["cedula"]),
            birth_date=_parse_date(str(args["birth_date"])),
            phone=str(args["phone"]),
            email=_optional(args.get("email")),
            branch=str(args.get("branch") or "URD"),
            insurer=_optional(args.get("insurer")),
            guardian_cedula=_optional(args.get("guardian_cedula")),
            consent_lopdp=bool(args.get("consent_lopdp")),
            call_id=ctx.call_id,
            now=ctx.now,
        )
        return {
            "patient_id": patient.id,
            "full_name": patient.full_name,
            "phone": patient.phone,
            "email": patient.email,
            "branch": patient.preferred_branch,
        }

    def _my_appointments(self, ctx: ToolContext) -> dict[str, Any]:
        subject = self._require_subject(ctx)
        appointments = self._services.appointments.list_for_patient(
            subject, from_dt=ctx.now, statuses=("scheduled",)
        )
        return {"appointments": [_appointment_cell(item) for item in appointments]}

    def _book(self, args: Mapping[str, Any], ctx: ToolContext) -> dict[str, Any]:
        subject = self._require_subject(ctx)
        appointment = self._services.booking.book(
            patient_id=subject,
            service_code=str(args["service"]),
            branch=str(args["branch"]),
            start_at=_parse_datetime(str(args["start_at"])),
            practitioner_id=_optional(args.get("practitioner_id")),
            call_id=ctx.call_id,
            now=ctx.now,
        )
        return _book_cell(appointment)

    def _reschedule(self, args: Mapping[str, Any], ctx: ToolContext) -> dict[str, Any]:
        subject = self._require_subject(ctx)
        appointment = self._services.booking.reschedule(
            patient_id=subject,
            appointment_id=str(args["appointment_id"]),
            start_at=_parse_datetime(str(args["start_at"])),
            practitioner_id=_optional(args.get("practitioner_id")),
            call_id=ctx.call_id,
            now=ctx.now,
        )
        return _book_cell(appointment)

    def _cancel(self, args: Mapping[str, Any], ctx: ToolContext) -> dict[str, Any]:
        subject = self._require_subject(ctx)
        appointment = self._services.booking.cancel(
            patient_id=subject,
            appointment_id=str(args["appointment_id"]),
            reason=_optional(args.get("reason")),
            call_id=ctx.call_id,
            now=ctx.now,
        )
        return {
            "appointment_id": appointment.id,
            "status": appointment.status,
            "cancelled_at": (appointment.updated_at or ctx.now).isoformat(),
        }

    def _request_human(self, args: Mapping[str, Any], ctx: ToolContext) -> dict[str, Any]:
        patient = (
            self._services.patients.get(ctx.subject_patient_id)
            if ctx.verified and ctx.subject_patient_id is not None
            else None
        )
        appointments = (
            tuple(self._services.appointments.list_for_patient(patient.id, from_dt=ctx.now))
            if patient is not None
            else ()
        )
        summary = build_summary(
            CallSummaryInput(
                intent=ctx.intent,
                tools_used=ctx.tools_used,
                appointments=appointments,
                patient=patient,
                verified=bool(patient is not None),
            ),
            now=ctx.now,
        )
        ticket = self._services.handoff.create_ticket(
            call_id=ctx.call_id,
            reason=str(args.get("reason") or "human_request"),
            priority="normal",
            summary=summary,
            now=ctx.now,
        )
        return {"ticket_id": ticket.id, "priority": ticket.priority}

    def _report_emergency(self, args: Mapping[str, Any], ctx: ToolContext) -> dict[str, Any]:
        description = str(args.get("description") or "emergencia")
        ticket = self._services.handoff.create_ticket(
            call_id=ctx.call_id,
            reason="emergency",
            priority="urgent",
            summary=f"Emergencia reportada: {description}",
            now=ctx.now,
        )
        return {
            "protocol": es_ec.EMERGENCY_PROTOCOL,
            "escalated": True,
            "target": EMERGENCY_PHONE,
            "ticket_id": ticket.id,
        }

    def _require_subject(self, ctx: ToolContext) -> str:
        if not ctx.subject_patient_id:
            raise ToolExecutionError("the caller is not verified")
        return ctx.subject_patient_id


def _optional(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise ToolExecutionError(es_ec.ERROR_INVALID_DATE) from error


def _parse_datetime(value: str) -> datetime:
    try:
        return datetime.fromisoformat(value)
    except ValueError as error:
        raise ToolExecutionError(es_ec.ERROR_INVALID_DATETIME) from error


def _appointment_cell(appointment: Any) -> dict[str, Any]:
    service = SERVICES.get(appointment.service_code)
    practitioner = PRACTITIONERS.get(appointment.practitioner_id)
    return {
        "appointment_id": appointment.id,
        "start_at": appointment.start_at.isoformat(),
        "service": service.name if service is not None else appointment.service_code,
        "service_code": appointment.service_code,
        "practitioner_id": appointment.practitioner_id,
        "practitioner": (
            practitioner.name if practitioner is not None else appointment.practitioner_id
        ),
        "branch": appointment.branch,
        "status": appointment.status,
    }


def _book_cell(appointment: Any) -> dict[str, Any]:
    """Fields tagged by the write tools in the policy catalogue."""
    service = SERVICES.get(appointment.service_code)
    return {
        "appointment_id": appointment.id,
        "start_at": appointment.start_at.isoformat(),
        "service": service.name if service is not None else appointment.service_code,
        "practitioner_id": appointment.practitioner_id,
        "branch": appointment.branch,
        "status": appointment.status,
    }


__all__ = ["ToolContext", "ToolExecutionError", "ToolExecutor", "ToolResult"]
