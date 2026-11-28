"""Post-call summaries limited to P0-P2 of the verified patient (S12, T7/T16)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage

from clinic_voice_agent.application.ports import ChatModelPort
from clinic_voice_agent.domain.models import AppointmentRecord, PatientRecord
from clinic_voice_agent.domain.policy.output_filter import OutputFilter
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
    tools = (
        ", ".join(es_ec.TOOL_LABELS.get(name, name) for name in data.tools_used)
        if data.tools_used
        else es_ec.SUMMARY_NO_TOOLS
    )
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


SUMMARY_SYSTEM_PROMPT = (
    "Eres la recepción de Clínica Dental Ceibo. Redacta para el operador un resumen "
    "breve de la llamada, en español de Ecuador y con un máximo de tres frases. "
    "Usa solo los datos incluidos en el mensaje; no inventes diagnósticos, "
    "alergias, tratamientos ni ningún dato clínico. No incluyas números de tarjeta "
    "ni claves. Responde únicamente con el resumen."
)


class SummaryService:
    """Summarize a finished call with the LLM, guarded and template-fallback."""

    def __init__(self, model: ChatModelPort | None, *, timeout_s: float = 20.0) -> None:
        if timeout_s <= 0:
            raise ValueError("timeout_s must be positive")
        self._model = model
        self._timeout_s = timeout_s

    async def summarize(
        self,
        data: CallSummaryInput,
        *,
        now: datetime | None = None,
        output_filter: OutputFilter | None = None,
    ) -> str:
        """Return the operator summary; never raise and never leak P3/P4."""
        template = build_summary(data, now=now)
        if self._model is None or not data.verified:
            return template
        try:
            model = self._model.build(())
            response = await asyncio.wait_for(
                model.ainvoke(self._messages(data, now=now)), timeout=self._timeout_s
            )
        except asyncio.CancelledError:
            raise
        except Exception:
            return template
        text = _content_text(getattr(response, "content", response)).strip()
        if not text:
            return template
        if output_filter is not None and output_filter.check(text).blocked:
            return template
        return text

    def _messages(self, data: CallSummaryInput, *, now: datetime | None) -> list[BaseMessage]:
        facts = build_summary(data, now=now)
        return [
            SystemMessage(content=SUMMARY_SYSTEM_PROMPT),
            HumanMessage(content=f"Datos verificados de la llamada:\n{facts}"),
        ]


def _content_text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(item) for item in content)
    return str(content)


__all__ = ["CallSummaryInput", "SummaryService", "build_summary"]
