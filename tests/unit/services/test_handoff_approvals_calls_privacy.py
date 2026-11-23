"""Handoff, approvals, calls, summary and privacy service tests (T7)."""

from __future__ import annotations

import json

from clinic_voice_agent.application.services.summary import CallSummaryInput, build_summary
from clinic_voice_agent.domain.clock import DEMO_NOW


def test_ticket_creation_audits_and_numbers_sequentially(clinic) -> None:
    bundle = clinic.bundle
    first = bundle.handoff.create_ticket(
        call_id="CALL-T7",
        reason="human_request",
        priority="normal",
        summary="El llamante pidió hablar con recepción.",
    )
    second = bundle.handoff.create_ticket(
        call_id="CALL-T7",
        reason="complaint",
        priority="urgent",
        summary="Reclamo por demora.",
    )
    assert first.id == "T0001"
    assert second.id == "T0002"
    assert bundle.tickets.list_for_call("CALL-T7")[0].reason == "human_request"
    assert _audit_events(clinic, "handoff.created")


def test_approval_request_decide_and_expire(clinic) -> None:
    bundle = clinic.bundle
    approval = bundle.approvals.request(
        call_id="CALL-T7",
        tool="cancel_appointment",
        args={"appointment_id": "A0001"},
        human_text="Cancelar cita del 2 dic 08:00",
        risk="high",
        rule_id="cancel_lt_24h",
    )
    assert approval.id == "AP0001"
    assert approval.status == "pending"
    decided = bundle.approvals.decide(
        approval.id, decision="approve", actor="recepcion", reason=None
    )
    assert decided.status == "approved"
    assert decided.decided_by == "recepcion"
    assert _audit_events(clinic, "approval.decided")

    rejected = bundle.approvals.request(
        call_id="CALL-T7",
        tool="cancel_appointment",
        args={"appointment_id": "A0002"},
        human_text="Cancelar cita del 9 dic 10:00",
        risk="high",
        rule_id="cancel_lt_24h",
    )
    with_raises = None
    try:
        bundle.approvals.decide(rejected.id, decision="reject", actor="recepcion", reason=None)
    except ValueError as error:  # reason is mandatory on reject
        with_raises = error
    assert with_raises is not None


def test_expire_due_marks_pending_approvals(clinic) -> None:
    bundle = clinic.bundle
    approval = bundle.approvals.request(
        call_id="CALL-T7",
        tool="cancel_appointment",
        args={"appointment_id": "A0001"},
        human_text="Cancelar cita",
        risk="high",
        rule_id="cancel_lt_24h",
    )
    later = DEMO_NOW.replace(hour=11, minute=0)
    assert bundle.approvals.expire_due(now=later) >= 1
    assert bundle.approvals_repo.get(approval.id).status == "expired"  # type: ignore[union-attr]


def test_call_lifecycle_and_redacted_turns(clinic) -> None:
    bundle = clinic.bundle
    call = bundle.calls.start(call_id="CALL-LIFE", channel="text", caller_label="+593 99 000 1001")
    assert call.status == "active"
    turn = bundle.calls.append_turn(
        call_id="CALL-LIFE",
        idx=0,
        role="caller",
        source="text",
        text="Mi cédula es 2801234564",
    )
    assert turn.text == "Mi cédula es 2801234564"
    assert "2801234564" not in turn.text_redacted
    assert "[CÉDULA]" in turn.text_redacted
    ended = bundle.calls.end("CALL-LIFE", reason="goodbye")
    assert ended.status == "ended"
    assert ended.ended_at is not None
    assert bundle.calls.attach_summary("CALL-LIFE", "Resumen de prueba") is True
    assert bundle.calls_repo.get("CALL-LIFE").summary == "Resumen de prueba"  # type: ignore[union-attr]
    assert _audit_events(clinic, "call.started")
    assert _audit_events(clinic, "call.ended")


def test_summary_contains_only_p0_to_p2_for_verified_patients(clinic) -> None:
    bundle = clinic.bundle
    patient = bundle.patients.get("P0001")
    assert patient is not None
    appointments = bundle.appointments.list_for_patient("P0001")
    summary = build_summary(
        CallSummaryInput(
            intent="cancelar una cita",
            tools_used=("get_my_appointments", "cancel_appointment"),
            appointments=tuple(appointments),
            patient=patient,
            verified=True,
        ),
        now=DEMO_NOW,
    )
    assert "cancelar una cita" in summary
    assert patient.full_name in summary
    assert patient.cedula in summary or "cédula" in summary
    assert "A0001" in summary
    clinical_phrase = _first_clinical_phrase(clinic, "P0001")
    assert clinical_phrase not in summary


def test_summary_of_an_unverified_caller_has_no_personal_data(clinic) -> None:
    summary = build_summary(
        CallSummaryInput(
            intent="consultar precios",
            tools_used=("get_price",),
            appointments=(),
            patient=None,
            verified=False,
        ),
        now=DEMO_NOW,
    )
    assert "consultar precios" in summary
    assert "no verificó" in summary
    patient = clinic.bundle.patients.get("P0001")
    assert patient is not None
    assert patient.full_name not in summary
    assert patient.phone not in summary


def test_privacy_erase_anonymizes_p1_and_p3_and_keeps_a_tombstone(clinic) -> None:
    bundle = clinic.bundle
    patient = bundle.patients.get("P0002")
    assert patient is not None
    phrase = _first_clinical_phrase(clinic, "P0002")
    assert phrase
    assert bundle.privacy.erase("P0002", actor="admin") is True
    erased = bundle.patients.get("P0002")
    assert erased is not None
    assert erased.erased_at is not None
    assert erased.full_name == "Paciente eliminado"
    assert erased.phone == ""
    assert erased.email == ""
    assert erased.cedula.startswith("ERASED-")
    record = _clinical_row(clinic, "P0002")
    assert record is not None
    assert all(value in {"", None} for value in record)
    events = _audit_payloads(clinic, "privacy.erased")
    assert any(payload.get("tombstone") is True for payload in events)
    assert phrase not in json.dumps(events, ensure_ascii=False)


def _first_clinical_phrase(clinic, patient_id: str) -> str:
    row = _clinical_row(clinic, patient_id)
    assert row is not None
    notes = str(row[2])
    return notes.split(";", maxsplit=1)[0].strip()


def _clinical_row(clinic, patient_id: str):
    with clinic.engine.connect() as connection:
        return connection.exec_driver_sql(
            "SELECT allergies, treatment_plan, notes, last_diagnosis "
            "FROM clinical_records WHERE patient_id = ?",
            (patient_id,),
        ).fetchone()


def _audit_events(clinic, event: str) -> list[object]:
    with clinic.engine.connect() as connection:
        return list(
            connection.exec_driver_sql(
                "SELECT event FROM audit_events WHERE event = ?", (event,)
            ).fetchall()
        )


def _audit_payloads(clinic, event: str) -> list[dict[str, object]]:
    with clinic.engine.connect() as connection:
        rows = connection.exec_driver_sql(
            "SELECT payload FROM audit_events WHERE event = ?", (event,)
        ).fetchall()
    return [json.loads(row[0]) for row in rows]
