"""Deterministic synthetic clinic data (S36, T7)."""

from __future__ import annotations

import hashlib
import itertools
import json
from datetime import date, datetime, timedelta
from pathlib import Path

import argon2

from clinic_voice_agent.adapters.persistence.db import session_scope
from clinic_voice_agent.adapters.persistence.repositories import (
    AppointmentRepository,
    CallRepository,
    PatientRepository,
    TraceRepository,
)
from clinic_voice_agent.adapters.persistence.seed import (
    DEMO_ROLES,
    create_demo_users,
    render_demo_markdown,
    seed_demo,
)
from clinic_voice_agent.domain.cedula import validate_cedula
from clinic_voice_agent.domain.clinic import OPENING_HOURS, SERVICES, practitioner_by_id
from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock
from clinic_voice_agent.domain.schedule import load_holidays
from tests.support.persistence import prepared_engine

DOCS_DIR = Path(__file__).resolve().parents[2] / "docs"


def _seed(tmp_path: Path):
    home, engine = prepared_engine(tmp_path)
    clock = FakeClock(DEMO_NOW)
    report = seed_demo(engine, clock)
    return home, engine, clock, report


def test_seed_builds_the_documented_dataset(tmp_path) -> None:
    _, engine, _, report = _seed(tmp_path)
    assert report.patients == 60
    assert report.appointments == 90
    assert report.minors == 8
    assert report.clinical_records == 60

    patients = PatientRepository(engine)
    everyone = [patients.get(f"P{index:04d}") for index in range(1, 61)]
    assert all(patient is not None for patient in everyone)
    for patient in everyone:
        assert patient is not None
        assert patient.cedula.startswith("28")
        assert validate_cedula(patient.cedula, allow_synthetic=True)
        assert patient.email.endswith("@paciente.example")
        assert patient.phone.startswith("+593 99 000 1")

    minors = [
        patient for patient in everyone if patient is not None and patient.guardian_id is not None
    ]
    assert len(minors) == 8
    for minor in minors:
        age = (
            DEMO_NOW.date().year
            - minor.birth_date.year
            - (
                (DEMO_NOW.date().month, DEMO_NOW.date().day)
                < (minor.birth_date.month, minor.birth_date.day)
            )
        )
        assert 5 <= age <= 16
    assert all(minor.guardian_id for minor in minors)
    assert patients.get("P0050").guardian_id == "P0004"  # type: ignore[union-attr]


def test_seed_fixtures_have_the_exact_properties(tmp_path) -> None:
    _, engine, _, _ = _seed(tmp_path)
    appointments = AppointmentRepository(engine)
    p0001 = appointments.list_for_patient("P0001")
    assert [(item.id, item.service_code, item.start_at.hour) for item in p0001] == [
        ("A0001", "LIM", 8),
        ("A0002", "LIM", 10),
    ]
    assert p0001[0].start_at.date() == date(2026, 12, 2)
    assert p0001[0].practitioner_id == "D01"
    assert p0001[0].branch == "URD"
    assert (p0001[0].start_at - DEMO_NOW).total_seconds() / 3600 == 23

    p0002 = appointments.list_for_patient("P0002")
    assert [(item.id, item.service_code) for item in p0002] == [("A0003", "RES")]
    with engine.connect() as connection:
        changes = connection.exec_driver_sql(
            "SELECT appointment_id, kind, at FROM appointment_changes ORDER BY id"
        ).fetchall()
    assert ("A0003", "reschedule", "2026-12-01T08:30:00-05:00") in changes

    assert appointments.list_for_patient("P0003", from_dt=DEMO_NOW) == []
    p0008 = appointments.list_for_patient("P0008", from_dt=DEMO_NOW)
    assert len(p0008) == 3
    p0005 = appointments.list_for_patient("P0005", statuses=("completed",))
    assert any(item.service_code == "ORV" for item in p0005)
    p0006 = appointments.list_for_patient("P0006", statuses=("completed",))
    assert any(item.service_code == "CON" for item in p0006)
    minor = PatientRepository(engine).get("P0050")
    assert minor is not None
    assert minor.guardian_id == "P0004"
    assert (
        DEMO_NOW.date().year
        - minor.birth_date.year
        - (
            (DEMO_NOW.date().month, DEMO_NOW.date().day)
            < (minor.birth_date.month, minor.birth_date.day)
        )
        == 9
    )
    with engine.connect() as connection:
        count = connection.exec_driver_sql("SELECT COUNT(*) FROM clinical_records").fetchone()
    assert count[0] == 60


def test_seed_includes_realistic_ended_call_history(tmp_path) -> None:
    _, engine, _, _ = _seed(tmp_path)
    with engine.connect() as connection:
        calls = connection.exec_driver_sql(
            "SELECT id, started_at, ended_at, duration_ms, status FROM calls ORDER BY started_at"
        ).fetchall()
        turns = connection.exec_driver_sql(
            "SELECT call_id, COUNT(*) FROM call_turns GROUP BY call_id"
        ).fetchall()
    assert len(calls) >= 6
    assert len(turns) == len(calls)
    by_call = {row[0]: row[1] for row in turns}
    for call_id, started_raw, ended_raw, duration_ms, status in calls:
        started = datetime.fromisoformat(started_raw)
        ended = datetime.fromisoformat(ended_raw)
        assert ended > started
        assert status != "active"
        assert duration_ms == int((ended - started).total_seconds() * 1000)
        assert 60_000 <= duration_ms <= 240_000
        assert by_call[call_id] >= 2


def test_seed_unverified_calls_carry_a_phone_hint(tmp_path) -> None:
    _, engine, _, _ = _seed(tmp_path)
    calls = CallRepository(engine).list(limit=50)
    unverified = [call for call in calls if not call.verified]
    assert len(unverified) >= 2
    phones = {
        patient.phone
        for index in range(1, 61)
        if (patient := PatientRepository(engine).get(f"P{index:04d}")) is not None
    }
    labels = {call.caller_label for call in unverified}
    assert labels & phones
    assert any(label and label.startswith("+593") and label not in phones for label in labels)


def test_seed_call_history_exposes_decision_chains(tmp_path) -> None:
    _, engine, _, _ = _seed(tmp_path)
    calls = CallRepository(engine)
    with engine.connect() as connection:
        call_ids = [
            row[0] for row in connection.exec_driver_sql("SELECT id FROM calls ORDER BY started_at")
        ]
    agent_turns = []
    for call_id in call_ids:
        for turn in calls.list_turns(call_id):
            if turn.role == "agent":
                agent_turns.append(turn)
    assert len(agent_turns) == len(call_ids)
    for turn in agent_turns:
        steps = [str(item.get("step")) for item in turn.decisions]
        assert steps[:3] == ["guard", "intent", "identity"]
        assert "output" in steps
    traces = TraceRepository(engine)
    for call_id in call_ids:
        assert traces.list_for_call(call_id)
    unverified = next(
        turn
        for turn in agent_turns
        if [str(item.get("status")) for item in turn.decisions if item.get("step") == "identity"]
        == ["required"]
    )
    tools = [item for item in unverified.decisions if item.get("step") == "tool"]
    assert tools
    assert tools[0]["status"] == "needs_identity"


def test_appointments_follow_practitioner_agenda_and_do_not_overlap(tmp_path) -> None:
    _, engine, _, _ = _seed(tmp_path)
    appointments = AppointmentRepository(engine)
    holidays = load_holidays()
    all_appointments = appointments.list_range(
        DEMO_NOW.replace(year=2026, month=11, day=1),
        DEMO_NOW.replace(year=2027, month=1, day=1),
    )
    assert len(all_appointments) == 90
    for appointment in all_appointments:
        service = SERVICES[appointment.service_code]
        assert appointment.status in {"scheduled", "completed", "cancelled", "no_show"}
        assert appointment.end_at - appointment.start_at == timedelta(minutes=service.duration_min)
        hours = OPENING_HOURS[appointment.start_at.weekday()]
        assert hours.start <= appointment.start_at.time()
        assert appointment.end_at.time() <= hours.end
        assert appointment.start_at.date() not in holidays
        practitioner = practitioner_by_id(appointment.practitioner_id)
        assert appointment.branch in practitioner.schedule
        assert appointment.start_at.weekday() in practitioner.schedule[appointment.branch]
    by_practitioner: dict[str, list] = {}
    for appointment in all_appointments:
        by_practitioner.setdefault(appointment.practitioner_id, []).append(appointment)
    for items in by_practitioner.values():
        ordered = sorted(items, key=lambda item: item.start_at)
        for earlier, later in itertools.pairwise(ordered):
            assert earlier.end_at <= later.start_at


def test_seed_is_idempotent_and_reset_rebuilds_identically(tmp_path) -> None:
    home, engine, clock, _ = _seed(tmp_path / "first")
    before = _database_hash(engine)
    assert seed_demo(engine, clock).created is False
    assert _database_hash(engine) == before

    _, second_engine, _, _ = _seed(tmp_path / "second")
    assert _database_hash(second_engine) == _database_hash(engine)

    report = seed_demo(engine, clock, reset=True)
    assert report.created is True
    assert _database_hash(engine) == before
    assert home.exists()


def test_demo_user_accounts_use_argon2_and_random_passwords(tmp_path) -> None:
    _, engine, _, _ = _seed(tmp_path)
    with session_scope(engine) as session:
        passwords = create_demo_users(session)
    assert set(passwords) == set(DEMO_ROLES)
    assert all(len(password) == 16 for password in passwords.values())
    with engine.connect() as connection:
        rows = connection.exec_driver_sql("SELECT username, password_hash FROM users").fetchall()
    assert {row[0] for row in rows} == set(DEMO_ROLES)
    hasher = argon2.PasswordHasher()
    for username, password in passwords.items():
        stored = next(row[1] for row in rows if row[0] == username)
        assert hasher.verify(stored, password) is True


def test_demo_markdown_matches_the_document(tmp_path) -> None:
    _, engine, _, _ = _seed(tmp_path)
    rendered = render_demo_markdown(engine)
    committed = (DOCS_DIR / "DEMO.md").read_text(encoding="utf-8")
    assert rendered.strip() == committed.strip()
    assert "P0001" in rendered
    assert "P0008" in rendered
    assert "P0050" in rendered


def _database_hash(engine) -> str:
    digest = hashlib.sha256()
    with engine.connect() as connection:
        tables = [
            row[0]
            for row in connection.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' AND name != 'alembic_version' "
                "AND name NOT LIKE 'kb_%' AND name NOT LIKE '_litestream%' ORDER BY name"
            ).fetchall()
        ]
        for table in tables:
            rows = connection.exec_driver_sql(
                f'SELECT * FROM "{table}" ORDER BY rowid'  # noqa: S608 - table from sqlite_master
            ).fetchall()
            digest.update(table.encode())
            digest.update(json.dumps([list(row) for row in rows], default=str).encode())
    return digest.hexdigest()
