"""Template post-call summaries limited to P0-P2 of the verified patient (S12, T7)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from clinic_voice_agent.domain.models import AppointmentRecord, PatientRecord
from clinic_voice_agent.domain.policy.redaction import mask_cedula
from clinic_voice_agent.domain.speech.datetime_es import date_to_words, time_to_words
from clinic_voice_agent.locale import es_ec


@dataclass(frozen=True, slots=True)
class CallSummaryInput:
    """Everything a post-call summary may mention (never P3)."""

    intent: str | None
    tools_used: tuple[str, ...]
    appointments: tuple[AppointmentRecord, ...]
    patient: PatientRecord | None
    verified: bool


def build_summary(data: CallSummaryInput, *, now: datetime | None = None) -> str:
    """Render the deterministic operator summary; unverified callers stay anonymous."""
    intent = (data.intent or "").strip() or es_ec.SUMMARY_NO_INTENT
    tools = ", ".join(data.tools_used) if data.tools_used else es_ec.SUMMARY_NO_TOOLS
    if not data.verified or data.patient is None:
        return es_ec.SUMMARY_UNVERIFIED.format(intent=intent, tools=tools)

    if data.appointments:
        reference = now
        rendered = []
        for appointment in data.appointments:
            if reference is not None:
                spoken_date = date_to_words(appointment.start_at.date(), reference.date())
                spoken_time = time_to_words(appointment.start_at.time())
            else:
                spoken_date = appointment.start_at.date().isoformat()
                spoken_time = appointment.start_at.strftime("%H:%M")
            rendered.append(
                f"{appointment.id} ({appointment.service_code}, {spoken_date}, {spoken_time})"
            )
        appointments = "; ".join(rendered)
    else:
        appointments = es_ec.SUMMARY_NO_APPOINTMENTS

    return es_ec.SUMMARY_VERIFIED.format(
        name=data.patient.full_name,
        cedula=mask_cedula(data.patient.cedula),
        phone=data.patient.phone,
        intent=intent,
        tools=tools,
        appointments=appointments,
    )


__all__ = ["CallSummaryInput", "build_summary"]
