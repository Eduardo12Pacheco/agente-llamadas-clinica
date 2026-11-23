"""Table and property tests for PII redaction (S14, D22)."""

from __future__ import annotations

import random

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clinic_voice_agent.domain.cedula import make_synthetic_cedula
from clinic_voice_agent.domain.policy.redaction import (
    contains_pii,
    mask_cedula,
    mask_phone,
    redact,
)


def test_acceptance_example_redacts_cedula_and_email() -> None:
    result = redact("Mi cédula es 2801234564 y mi correo ana@paciente.example")
    assert "[CÉDULA]" in result
    assert "[EMAIL]" in result
    assert "2801234564" not in result
    assert "ana@paciente.example" not in result


@pytest.mark.parametrize(
    "phone",
    [
        "+593 99 000 0100",
        "+593990000100",
        "0990000100",
        "(04) 000-0100",
        "593 99 000 0100",
    ],
)
def test_phone_shapes_are_redacted(phone: str) -> None:
    result = redact(f"Llame al {phone} por favor")
    assert "[TELÉFONO]" in result
    assert any(ch.isdigit() for ch in result.replace("[TELÉFONO]", "")) is False


@pytest.mark.parametrize(
    "date_text",
    [
        "15/03/1995",
        "15-03-1995",
        "2026-12-02",
        "15 de marzo de 1995",
        "primero de enero de 2005",
    ],
)
def test_dates_are_redacted(date_text: str) -> None:
    result = redact(f"Su fecha es {date_text}, muchas gracias")
    assert "[FECHA]" in result
    assert date_text not in result


def test_spoken_digit_runs_are_redacted() -> None:
    result = redact("Escuché: dos, ocho, cero, uno, dos, tres, cuatro, cinco, seis, cuatro.")
    assert "[NÚMERO]" in result
    assert "dos, ocho" not in result


def test_short_spoken_runs_are_kept() -> None:
    result = redact("Tengo dos citas y tres preguntas")
    assert result == "Tengo dos citas y tres preguntas"


def test_api_keys_are_redacted() -> None:
    result = redact("key=sk-abcdefghijklmnopqrstuvwxyz0123456789 end")
    assert "[REDACTED_KEY]" in result
    assert "sk-abc" not in result


def test_ten_digit_spaced_cedula_is_redacted() -> None:
    result = redact("cédula 28 012 345 64")
    assert "[CÉDULA]" in result
    assert "28 012" not in result


def test_mask_cedula() -> None:
    assert mask_cedula("2801234564") == "28******64"
    assert mask_cedula("1710034065") == "17******65"
    assert mask_cedula("123") == "***"


def test_mask_phone() -> None:
    assert mask_phone("+593 99 000 0100") == "********0100"
    assert mask_phone("0990000100") == "******0100"
    assert mask_phone("12") == "**"


@pytest.mark.parametrize(
    "text",
    [
        "Mi cédula es 2801234564",
        "Escriba a ana@paciente.example",
        "Llame al +593 99 000 0100",
        "Nací el 15/03/1995",
        "sk-abcdefghijklmnopqrstuvwxyz012345",
    ],
)
def test_contains_pii_true(text: str) -> None:
    assert contains_pii(text) is True


@pytest.mark.parametrize(
    "text",
    [
        "Buenos días, quisiera una cita",
        "La limpieza cuesta cuarenta dólares",
        "Atendemos de lunes a viernes",
        "",
    ],
)
def test_contains_pii_false(text: str) -> None:
    assert contains_pii(text) is False


@pytest.mark.parametrize(
    "text",
    [
        "Mi cédula es 2801234564 y mi correo ana@paciente.example",
        "Llame al +593 99 000 0100 o al (04) 000-0100",
        "Fecha 15 de marzo de 1995",
        "Escuché: dos, ocho, cero, uno, dos, tres",
        "Sin datos personales",
        "sk-abcdefghijklmnopqrstuvwxyz012345",
    ],
)
def test_redact_is_idempotent(text: str) -> None:
    once = redact(text)
    assert redact(once) == once


@given(st.text())
def test_redact_never_raises_and_is_idempotent(text: str) -> None:
    once = redact(text)
    assert isinstance(once, str)
    assert redact(once) == once


@given(st.randoms(use_true_random=False), st.integers(min_value=1, max_value=999))
def test_no_synthetic_identifier_survives(rng: random.Random, index: int) -> None:
    cedula = make_synthetic_cedula(rng)
    phone = f"+593 99 000 {index:04d}"
    email = f"paciente{index}@paciente.example"
    text = f"cédula {cedula}; teléfono {phone}; correo {email}"
    result = redact(text)
    assert cedula not in result
    assert phone not in result
    assert email not in result
    assert contains_pii(result) is False


def test_redact_collapses_multiple_identifiers() -> None:
    text = "A: 2801234564, B: 0990000100, C: otro@paciente.example"
    result = redact(text)
    assert result.count("[CÉDULA]") == 1
    assert result.count("[TELÉFONO]") == 1
    assert result.count("[EMAIL]") == 1
    assert "2801234564" not in result
    assert "0990000100" not in result
    assert "otro@paciente.example" not in result
