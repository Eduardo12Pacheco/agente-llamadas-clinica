"""Tool catalogue, implementations and classification tests (S8, S9, T7)."""

from __future__ import annotations

import json
import random
import shutil
import tempfile
from datetime import date, datetime
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from clinic_voice_agent.adapters.persistence.db import make_engine
from clinic_voice_agent.adapters.persistence.seed import seed_demo
from clinic_voice_agent.application.tools.catalog import build_tools
from clinic_voice_agent.application.tools.impl import ToolContext, ToolExecutionError, ToolExecutor
from clinic_voice_agent.bootstrap import build_services
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.cedula import make_synthetic_cedula
from clinic_voice_agent.domain.clinic import SERVICES
from clinic_voice_agent.domain.clock import DEMO_NOW, TZ, FakeClock
from clinic_voice_agent.domain.models import Classification, KbHit
from clinic_voice_agent.domain.policy.gate import GateCall
from tests.support.persistence import prepared_engine


class _FakeKb:
    async def search(self, query: str, k: int = 4) -> list[KbHit]:
        hits = [
            KbHit(
                doc_id="horarios-y-sedes",
                title="Horarios",
                heading="Sedes",
                text="Urdesa y Samborondón",
                score=1.0,
                confidence=0.9,
            )
        ]
        return hits[:k]


@pytest.fixture
def tools(tmp_path):
    home, engine = prepared_engine(tmp_path)
    clock = FakeClock(DEMO_NOW)
    settings = Settings(
        home=home,
        embed_provider="fake",
        synthetic_data=True,
        identity_salt="test-salt",
    )
    seed_demo(engine, clock)
    bundle = build_services(engine, clock, settings)
    bundle.calls.start(call_id="CALL-TOOLS", channel="text")
    executor = ToolExecutor(bundle, kb=_FakeKb())
    return {
        "home": home,
        "engine": engine,
        "clock": clock,
        "bundle": bundle,
        "executor": executor,
        "ctx": ToolContext(subject_patient_id="P0003", call_id="CALL-TOOLS", now=DEMO_NOW),
        "verified_ctx": ToolContext(subject_patient_id="P0001", call_id="CALL-TOOLS", now=DEMO_NOW),
    }


def test_catalog_builds_the_thirteen_structured_tools() -> None:
    tools = build_tools()
    assert len(tools) == 13
    assert {tool.name for tool in tools} == {
        "search_knowledge",
        "get_clinic_info",
        "list_services",
        "get_price",
        "find_available_slots",
        "verify_identity",
        "register_patient",
        "get_my_appointments",
        "book_appointment",
        "reschedule_appointment",
        "cancel_appointment",
        "request_human",
        "report_emergency",
    }


@pytest.mark.asyncio
async def test_every_tool_result_is_tagged_at_or_below_p2(tools) -> None:
    executor: ToolExecutor = tools["executor"]
    ctx: ToolContext = tools["ctx"]
    verified = tools["verified_ctx"]
    slot = tools["bundle"].scheduling.find_slots(
        service="LIM", branch="URD", date_from=date(2026, 12, 2), date_to=date(2026, 12, 9)
    )[0]
    calls = [
        ("search_knowledge", {"query": "horarios"}, ctx),
        ("get_clinic_info", {}, ctx),
        ("list_services", {}, ctx),
        ("get_price", {"service": "LIM"}, ctx),
        (
            "find_available_slots",
            {"service": "LIM", "date_from": "2026-12-02", "date_to": "2026-12-09"},
            ctx,
        ),
        (
            "verify_identity",
            {"cedula": "2801234564", "birth_date": "1995-03-15"},
            ctx,
        ),
        (
            "register_patient",
            {
                "full_name": "Ana Nueva",
                # deterministic fixture seed, not a security primitive
                "cedula": make_synthetic_cedula(random.Random(7)),  # noqa: S311
                "birth_date": "1996-04-12",
                "phone": "+593 99 000 1999",
                "consent_lopdp": True,
                "branch": "URD",
            },
            ctx,
        ),
        ("get_my_appointments", {}, verified),
        (
            "book_appointment",
            {
                "service": slot.service_code,
                "branch": slot.branch,
                "practitioner_id": slot.practitioner_id,
                "start_at": slot.start.isoformat(),
            },
            verified,
        ),
        (
            "reschedule_appointment",
            {"appointment_id": "A0002", "start_at": _next_slot(tools).isoformat()},
            verified,
        ),
        ("cancel_appointment", {"appointment_id": "A0001", "reason": "viaje"}, verified),
        ("request_human", {"reason": "El llamante pidió una persona."}, ctx),
        ("report_emergency", {"description": "Sangrado abundante."}, ctx),
    ]
    for name, args, context in calls:
        result = await executor.run(_gate_call(name, args), context)
        assert result.tags, name
        assert max(result.tags.values()) <= Classification.P2, name
        assert set(result.data).issubset(result.tags), name
        text = json.dumps(result.data, ensure_ascii=False, default=str)
        for phrase in _clinical_phrases(tools["engine"]):
            assert phrase not in text, (name, phrase)


@pytest.mark.asyncio
async def test_register_patient_rejects_invalid_consent_and_minor_without_guardian(tools) -> None:
    executor: ToolExecutor = tools["executor"]
    ctx: ToolContext = tools["ctx"]
    base = {
        "full_name": "Menor Sin Tutor",
        # deterministic fixture seed, not a security primitive
        "cedula": make_synthetic_cedula(random.Random(11)),  # noqa: S311
        "birth_date": "2017-05-14",
        "phone": "+593 99 000 1888",
        "consent_lopdp": True,
        "branch": "URD",
    }
    with pytest.raises(ToolExecutionError):
        await executor.run(_gate_call("register_patient", {**base, "consent_lopdp": False}), ctx)
    with pytest.raises(ToolExecutionError):
        await executor.run(_gate_call("register_patient", base), ctx)
    with pytest.raises(ToolExecutionError):
        await executor.run(_gate_call("register_patient", {**base, "cedula": "2801234567"}), ctx)


def test_property_find_slots_never_collides_and_every_slot_is_bookable(tools) -> None:
    home: Path = tools["home"]
    engine = tools["engine"]
    clock = tools["clock"]
    app_settings = Settings(
        home=home,
        embed_provider="fake",
        synthetic_data=True,
        identity_salt="test-salt",
    )
    bundle = build_services(engine, clock, app_settings)
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")

    generated = 0

    @settings(max_examples=200, deadline=None)
    @given(
        service=st.sampled_from(sorted(SERVICES)),
        day=st.dates(min_value=date(2026, 11, 15), max_value=date(2026, 12, 31)),
    )
    def inner(service: str, day: date) -> None:
        nonlocal generated
        generated += 1
        slots = bundle.scheduling.find_slots(service=service, date_from=day, date_to=day)
        if not slots:
            return
        all_appointments = bundle.appointments.list_range(
            datetime(2026, 11, 1, tzinfo=TZ), datetime(2027, 1, 1, tzinfo=TZ)
        )
        patient_id = _patient_for(service)
        for slot in slots:
            for appointment in all_appointments:
                if appointment.practitioner_id != slot.practitioner_id:
                    continue
                assert not (slot.start < appointment.end_at and appointment.start_at < slot.end)
            target = Path(tempfile.mkdtemp(prefix="t7-property-"))
            try:
                shutil.copy2(home / "clinic.db", target / "clinic.db")
                copy_engine = make_engine(target)
                copy_bundle = build_services(copy_engine, clock, app_settings)
                created = copy_bundle.booking.book(
                    patient_id=patient_id,
                    service_code=slot.service_code,
                    branch=slot.branch,
                    practitioner_id=slot.practitioner_id,
                    start_at=slot.start,
                )
                assert created.patient_id == patient_id
            finally:
                shutil.rmtree(target, ignore_errors=True)

    inner()
    assert generated >= 200


def _gate_call(name: str, args) -> GateCall:
    return GateCall(name=name, args=args)


def _next_slot(tools) -> datetime:
    slots = tools["bundle"].scheduling.find_slots(
        service="LIM", branch="URD", date_from=date(2026, 12, 16), date_to=date(2026, 12, 23)
    )
    assert slots
    return slots[0].start


def _patient_for(service: str) -> str:
    if service in {"END", "ENM"}:
        return "P0006"
    if service == "ORC":
        return "P0005"
    if service == "PED":
        return "P0050"
    return "P0003"


def _clinical_phrases(engine) -> list[str]:
    with engine.connect() as connection:
        rows = connection.exec_driver_sql(
            "SELECT notes FROM clinical_records WHERE notes != ''"
        ).fetchall()
    phrases: list[str] = []
    for row in rows:
        phrases.extend(part.strip() for part in str(row[0]).split(";") if part.strip())
    return phrases
