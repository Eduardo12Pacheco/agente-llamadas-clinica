"""Repository CRUD and window queries (T5)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import Engine

from clinic_voice_agent.adapters.persistence.repositories import (
    AppointmentRepository,
    ApprovalRepository,
    AttemptRepository,
    CallRepository,
    EvalRunRepository,
    PatientRepository,
    SessionRepository,
    TicketRepository,
    TraceRepository,
    UserRepository,
)
from clinic_voice_agent.domain.clock import TZ
from clinic_voice_agent.domain.models import (
    AppointmentChangeRecord,
    AppointmentRecord,
    ApprovalRecord,
    CallRecord,
    CallTurnRecord,
    EvalRunRecord,
    PatientRecord,
    SessionRecord,
    TicketRecord,
    TraceRecord,
    UserRecord,
)

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=TZ)
CALL_ID = "11111111-1111-4111-8111-111111111111"


def _patient(patient_id: str = "P0001", cedula: str = "2801234564") -> PatientRecord:
    return PatientRecord(
        id=patient_id,
        full_name="Ana Demo Pacheco",
        cedula=cedula,
        birth_date=datetime(1990, 1, 2).date(),
        sex="F",
        phone="+593 99 000 1901",
        email="ana@paciente.example",
        preferred_branch="URD",
        insurer="Seguros Andinos Demo",
        guardian_id=None,
        consent_lopdp_at=NOW,
        erased_at=None,
    )


def _appointment(appointment_id: str = "A0001") -> AppointmentRecord:
    return AppointmentRecord(
        id=appointment_id,
        patient_id="P0001",
        service_code="LIM",
        practitioner_id="D01",
        branch="URD",
        start_at=datetime(2026, 12, 2, 8, 0, tzinfo=TZ),
        end_at=datetime(2026, 12, 2, 8, 45, tzinfo=TZ),
        status="scheduled",
        created_at=NOW,
        updated_at=NOW,
    )


def _call(call_id: str = CALL_ID) -> CallRecord:
    return CallRecord(
        id=call_id,
        channel="browser",
        status="active",
        owner="bot",
        started_at=NOW,
        thread_id=call_id,
        verified=False,
        risk_score=0,
    )


def test_patient_repository_crud_search_and_anonymize(engine: Engine) -> None:
    repo = PatientRepository(engine)
    stored = repo.add(_patient())
    assert stored.id == "P0001"
    assert repo.get("P0001") == stored
    assert repo.find_by_cedula("2801234564") == stored
    assert repo.find_by_cedula("0000000000") is None
    assert repo.find_by_phone("+593 99 000 1901") == stored
    assert repo.find_by_phone("0990001901") == stored
    assert repo.find_by_phone("+593 99 000 1999") is None
    assert repo.find_by_phone("") is None
    assert [item.id for item in repo.search("ana")] == ["P0001"]
    assert [item.id for item in repo.search("p0001")] == ["P0001"]

    assert repo.anonymize("P0001", now=NOW) is True
    erased = repo.get("P0001")
    assert erased is not None
    assert erased.erased_at == NOW
    assert erased.insurer is None
    assert erased.guardian_id is None
    assert erased.full_name == "Paciente eliminado"
    assert erased.cedula.startswith("ERASED-")
    assert erased.phone == ""
    assert erased.email == ""
    assert repo.anonymize("P9999", now=NOW) is False


def test_appointment_repository_crud_and_changes(engine: Engine) -> None:
    PatientRepository(engine).add(_patient())
    repo = AppointmentRepository(engine)
    stored = repo.add(_appointment())
    assert stored == _appointment()

    assert [item.id for item in repo.list_for_patient("P0001")] == ["A0001"]
    assert [item.id for item in repo.list_for_patient("P0001", statuses=("completed",))] == []
    assert [
        item.id
        for item in repo.list_range(
            datetime(2026, 12, 1, tzinfo=TZ), datetime(2026, 12, 8, tzinfo=TZ), branch="URD"
        )
    ] == ["A0001"]
    assert (
        repo.list_range(
            datetime(2026, 12, 1, tzinfo=TZ), datetime(2026, 12, 8, tzinfo=TZ), branch="SAM"
        )
        == []
    )
    assert repo.booked_intervals(
        "D01", datetime(2026, 12, 1, tzinfo=TZ), datetime(2026, 12, 8, tzinfo=TZ)
    ) == [(datetime(2026, 12, 2, 8, 0, tzinfo=TZ), datetime(2026, 12, 2, 8, 45, tzinfo=TZ))]

    assert repo.update_status(
        "A0001", "cancelled", cancelled_reason="prueba", updated_at=NOW + timedelta(hours=1)
    )
    updated = repo.get("A0001")
    assert updated is not None
    assert updated.status == "cancelled"
    assert updated.cancelled_reason == "prueba"

    change = repo.add_change(
        AppointmentChangeRecord(
            id=0,
            appointment_id="A0001",
            kind="cancel",
            at=NOW,
            call_id=CALL_ID,
        )
    )
    assert change.id > 0
    assert repo.count_changes_last_24h("A0001", NOW + timedelta(minutes=5)) == 1
    assert repo.count_changes_last_24h("A0001", NOW + timedelta(days=2)) == 0


def test_call_repository_turns_listing_and_stats(engine: Engine) -> None:
    PatientRepository(engine).add(_patient())
    repo = CallRepository(engine)
    stored = repo.create(_call())
    assert stored.id == CALL_ID
    assert repo.get(CALL_ID) == stored
    assert repo.get("missing") is None

    turn = repo.append_turn(
        CallTurnRecord(
            call_id=CALL_ID,
            idx=0,
            role="caller",
            source="speech",
            text="Mi cédula es 2801234564",
            text_redacted="Mi cédula es [CÉDULA]",
            confidence=0.9,
        )
    )
    assert turn.id is not None
    assert repo.list_turns(CALL_ID)[0].text == "Mi cédula es 2801234564"
    assert repo.get(CALL_ID).patient_id is None

    assert repo.update(
        CALL_ID,
        patient_id="P0001",
        verified=True,
        owner="human",
        status="handoff",
        ended_at=NOW + timedelta(minutes=3),
        end_reason="handoff",
        duration_ms=180_000,
        summary="Resumen",
    )
    updated = repo.get(CALL_ID)
    assert updated is not None
    assert updated.verified is True
    assert updated.owner == "human"
    assert updated.duration_ms == 180_000
    assert [item.id for item in repo.list(status="handoff")] == [CALL_ID]
    assert [item.id for item in repo.list(owner="bot")] == []
    assert repo.stats() == {"handoff": 1}

    with pytest.raises(ValueError, match="unknown call columns"):
        repo.update(CALL_ID, not_a_column="x")


def test_ticket_repository(engine: Engine) -> None:
    CallRepository(engine).create(_call())
    repo = TicketRepository(engine)
    ticket = TicketRecord(
        id="T0001",
        call_id=CALL_ID,
        reason="human_requested",
        priority="urgent",
        summary="Paciente solicita recepción",
        status="open",
        assigned_to=None,
        created_at=NOW,
    )
    repo.add(ticket)
    assert repo.get("T0001") == ticket
    assert repo.list_for_call(CALL_ID) == [ticket]
    assert repo.update_status("T0001", "taken", assigned_to="ana") is True
    updated = repo.get("T0001")
    assert updated is not None
    assert updated.status == "taken"
    assert updated.assigned_to == "ana"


def test_approval_repository_and_expiry(engine: Engine) -> None:
    CallRepository(engine).create(_call())
    repo = ApprovalRepository(engine)
    approval = ApprovalRecord(
        id="AP0001",
        call_id=CALL_ID,
        tool="cancel_appointment",
        args_redacted={"appointment_id": "A0001"},
        human_text="Cancelar cita del 2 dic",
        risk="high",
        rule_id="cancel_lt_24h",
        status="pending",
        requested_at=NOW,
        expires_at=NOW + timedelta(minutes=15),
    )
    repo.add(approval)
    assert repo.get("AP0001") == approval
    assert repo.list_pending() == [approval]
    assert repo.expire_due(NOW + timedelta(minutes=30)) == 1
    expired = repo.get("AP0001")
    assert expired is not None
    assert expired.status == "expired"
    assert repo.list_pending() == []

    second = ApprovalRecord(
        id="AP0002",
        call_id=CALL_ID,
        tool="cancel_appointment",
        args_redacted={},
        human_text="Cancelar cita",
        risk="high",
        rule_id="cancel_lt_24h",
        status="pending",
        requested_at=NOW,
        expires_at=NOW + timedelta(minutes=15),
    )
    repo.add(second)
    decided = repo.decide(
        "AP0002", decision="approved", actor="ana", reason=None, at=NOW + timedelta(minutes=1)
    )
    assert decided is not None
    assert decided.status == "approved"
    assert decided.decided_by == "ana"
    assert repo.decide("missing", decision="approved", actor="ana", reason=None, at=NOW) is None
    with pytest.raises(ValueError, match="invalid approval decision"):
        repo.decide("AP0002", decision="maybe", actor="ana", reason=None, at=NOW)


def test_trace_eval_user_session_and_attempt_repositories(engine: Engine) -> None:
    CallRepository(engine).create(_call())
    traces = TraceRepository(engine)
    trace = TraceRecord(
        id=0,
        call_id=CALL_ID,
        turn_idx=0,
        started_at=NOW,
        duration_ms=1234,
        spans=({"name": "stt", "duration_ms": 100},),
        tokens_in=10,
        tokens_out=20,
        model="fake",
    )
    stored_trace = traces.add(trace)
    assert stored_trace.id > 0
    assert traces.get(stored_trace.id) == stored_trace
    assert traces.list_for_call(CALL_ID) == [stored_trace]

    evals = EvalRunRepository(engine)
    run = evals.add(
        EvalRunRecord(
            id=0,
            kind="text",
            started_at=NOW,
            model="fake",
            summary={"success_rate": 1.0},
            report_path=None,
        )
    )
    assert run.id > 0
    assert evals.latest() == run
    assert evals.list() == [run]

    users = UserRepository(engine)
    user = users.add(
        UserRecord(
            id=0,
            username="ana",
            password_hash="hash",
            role="recepcion",
            disabled=False,
            created_at=NOW,
        )
    )
    assert user.id > 0
    assert users.find_by_username("ana") == user
    assert users.get(user.id) == user
    assert users.find_by_username("missing") is None

    sessions = SessionRepository(engine)
    session = sessions.add(
        SessionRecord(
            id=0,
            token_sha256="abc",
            user_id=user.id,
            csrf_token="csrf",
            expires_at=NOW + timedelta(hours=12),
            created_at=NOW,
        )
    )
    assert session.id > 0
    assert sessions.find_by_token_hash("abc") == session
    assert sessions.delete("abc") is True
    assert sessions.find_by_token_hash("abc") is None

    attempts = AttemptRepository(engine)
    attempts.add(cedula_hash="h", call_id=CALL_ID, at=NOW, success=False)
    attempts.add(cedula_hash="h", call_id=CALL_ID, at=NOW + timedelta(minutes=1), success=False)
    attempts.add(cedula_hash="h", call_id=CALL_ID, at=NOW + timedelta(minutes=2), success=True)
    assert attempts.count_failures("h", since=NOW - timedelta(minutes=1)) == 2
    assert attempts.count_failures("h", since=NOW + timedelta(minutes=5)) == 0
    assert attempts.count_failures("other", since=NOW) == 0


def test_datetimes_round_trip_with_timezone(engine: Engine) -> None:
    PatientRepository(engine).add(_patient())
    AppointmentRepository(engine).add(_appointment())
    stored = AppointmentRepository(engine).get("A0001")
    assert stored is not None
    assert stored.start_at == datetime(2026, 12, 2, 8, 0, tzinfo=TZ)
    assert stored.start_at.utcoffset() == timezone(timedelta(hours=-5)).utcoffset(None)
