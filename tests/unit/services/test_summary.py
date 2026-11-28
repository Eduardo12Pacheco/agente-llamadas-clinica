"""LLM post-call summary with a deterministic P0-P2 template fallback (S12, T16)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest

from clinic_voice_agent.application.services.summary import (
    CallSummaryInput,
    SummaryService,
    build_summary,
)
from clinic_voice_agent.domain.clock import DEMO_NOW
from clinic_voice_agent.domain.models import AppointmentRecord, PatientRecord
from clinic_voice_agent.domain.policy.output_filter import (
    AllowedValues,
    ForbiddenValues,
    OutputFilter,
)

PATIENT = PatientRecord(
    id="P0001",
    full_name="Ana Lucía Vera",
    cedula="2801234564",
    birth_date=date(1990, 3, 15),
    sex="F",
    phone="+593 99 000 1001",
    email="ana.vera@paciente.example",
    preferred_branch="URD",
)

APPOINTMENT = AppointmentRecord(
    id="A0001",
    patient_id="P0001",
    service_code="LIM",
    practitioner_id="D01",
    branch="URD",
    start_at=DEMO_NOW + timedelta(days=1),
    end_at=DEMO_NOW + timedelta(days=1, minutes=45),
    status="scheduled",
)

DATA = CallSummaryInput(
    intent="agendar una limpieza",
    tools_used=("find_available_slots", "book_appointment"),
    appointments=(APPOINTMENT,),
    patient=PATIENT,
    verified=True,
)


class _CountingModel:
    """Minimal ChatModelPort double that records calls and returns a fixed text."""

    def __init__(self, text: str | None = None, *, error: Exception | None = None) -> None:
        self.text = text
        self.error = error
        self.calls = 0
        self.prompts: list[str] = []

    def build(self, tools: Any) -> Any:
        del tools
        model = self

        class _Runnable:
            async def ainvoke(self, messages: Any, **kwargs: Any) -> Any:
                del kwargs
                model.calls += 1
                model.prompts.append(
                    "\n".join(str(getattr(item, "content", "")) for item in messages)
                )
                if model.error is not None:
                    raise model.error

                class _Message:
                    content = model.text

                return _Message()

        return _Runnable()

    def describe(self) -> Any:
        raise NotImplementedError

    async def healthcheck(self) -> Any:
        raise NotImplementedError


def _filter() -> OutputFilter:
    return OutputFilter(
        AllowedValues(
            frozenset(
                {
                    "Ana Lucía Vera",
                    "2801234564",
                    "+593 99 000 1001",
                    "ana.vera@paciente.example",
                }
            )
        ),
        ForbiddenValues(frozenset({"+593 99 000 0777"})),
        "",
    )


async def test_model_summary_is_used_when_it_passes_the_output_filter() -> None:
    model = _CountingModel("La paciente agendó una limpieza para mañana.")
    service = SummaryService(model)
    summary = await service.summarize(DATA, now=DEMO_NOW, output_filter=_filter())
    assert summary == "La paciente agendó una limpieza para mañana."
    assert model.calls == 1
    assert "Ana Lucía Vera" in model.prompts[0]
    assert "agendar una limpieza" in model.prompts[0]
    assert "DIAGNÓSTICO" not in model.prompts[0].split("Datos verificados")[0]


async def test_model_failure_falls_back_to_the_deterministic_template() -> None:
    service = SummaryService(_CountingModel(error=RuntimeError("model down")))
    summary = await service.summarize(DATA, now=DEMO_NOW, output_filter=_filter())
    assert summary == build_summary(DATA, now=DEMO_NOW)


async def test_blocked_model_output_falls_back_to_the_template() -> None:
    # A foreign cédula shape is never allowed, even inside a summary.
    model = _CountingModel("El paciente dejó el número 1710034065.")
    summary = await SummaryService(model).summarize(DATA, now=DEMO_NOW, output_filter=_filter())
    assert summary == build_summary(DATA, now=DEMO_NOW)
    assert model.calls == 1


async def test_unverified_callers_never_reach_the_model() -> None:
    model = _CountingModel("Resumen inventado con datos personales.")
    unverified = CallSummaryInput(
        intent="consultar precios",
        tools_used=("get_price",),
        appointments=(),
        patient=None,
        verified=False,
    )
    summary = await SummaryService(model).summarize(unverified, now=DEMO_NOW)
    assert model.calls == 0
    assert "no verificó" in summary
    assert PATIENT.full_name not in summary


async def test_no_model_uses_the_template() -> None:
    assert await SummaryService(None).summarize(DATA, now=DEMO_NOW) == build_summary(
        DATA, now=DEMO_NOW
    )


async def test_empty_model_text_uses_the_template() -> None:
    summary = await SummaryService(_CountingModel("   ")).summarize(
        DATA, now=DEMO_NOW, output_filter=_filter()
    )
    assert summary == build_summary(DATA, now=DEMO_NOW)


def test_deterministic_summary_uses_spanish_tool_labels() -> None:
    summary = build_summary(DATA, now=DEMO_NOW)
    assert "Buscar horarios" in summary
    assert "Agendar cita" in summary
    assert "find_available_slots" not in summary
    assert "book_appointment" not in summary


def test_summary_service_rejects_negative_timeout() -> None:
    with pytest.raises(ValueError, match="timeout_s"):
        SummaryService(None, timeout_s=0)
