"""Deterministic spoken read-back templates (S7, T7)."""

from __future__ import annotations

from clinic_voice_agent.application.tools.readback import build_readback
from clinic_voice_agent.domain.clinic import POLICY_TEXTS
from clinic_voice_agent.domain.clock import DEMO_NOW


def test_booking_readback_is_fully_verbalized() -> None:
    text = build_readback(
        "book_appointment",
        {
            "service": "LIM",
            "branch": "URD",
            "practitioner_id": "D01",
            "start_at": "2026-12-02T08:00:00-05:00",
        },
        now=DEMO_NOW,
    )
    assert text.startswith("Voy a agendar limpieza dental")
    assert "doctora Valeria Mendoza" in text
    assert "sede Urdesa" in text
    assert "miércoles dos de diciembre" in text
    assert "ocho de la mañana" in text
    assert "cuarenta dólares" in text
    assert text.endswith("¿Es correcto?")
    assert not any(character.isdigit() for character in text)


def test_cancel_readback_adds_the_policy_and_approval_note_under_24_hours() -> None:
    text = build_readback(
        "cancel_appointment",
        {"appointment_id": "A0001"},
        now=DEMO_NOW,
        appointment_start="2026-12-02T08:00:00-05:00",
        service_code="LIM",
    )
    assert "Voy a cancelar su cita de limpieza dental" in text
    assert POLICY_TEXTS["cancellation"] in text
    assert "requiere la aprobación de recepción" in text
    assert not any(
        character.isdigit() for character in text.replace(POLICY_TEXTS["cancellation"], "")
    )


def test_register_readback_includes_the_lopdp_consent_question() -> None:
    text = build_readback(
        "register_patient",
        {
            "full_name": "Ana Demo",
            "cedula": "2801234564",
            "phone": "+593 99 000 1001",
            "birth_date": "1995-03-15",
        },
        now=DEMO_NOW,
    )
    assert "Ana Demo" in text
    assert "dos ocho" in text
    assert "Ley Orgánica de Protección de Datos Personales" in text
    assert text.endswith("¿Es correcto?")


def test_reschedule_readback_mentions_old_and_new_slots() -> None:
    text = build_readback(
        "reschedule_appointment",
        {"appointment_id": "A0001"},
        now=DEMO_NOW,
        old_start="2026-12-02T08:00:00-05:00",
        new_start="2026-12-09T10:00:00-05:00",
    )
    assert "Voy a cambiar su cita" in text
    assert "dos de diciembre" in text
    assert "nueve de diciembre" in text
    assert text.endswith("¿Es correcto?")
