"""Tests for the voice-style formatter and speech verbalizer (S17, S19, D17)."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock
from clinic_voice_agent.domain.speech.formatter import (
    SpeechFormatter,
    split_sentences,
    verbalize_for_speech,
)

TIME_WORDS = re.compile(
    r"\b(?:a )?las? [a-záéíóúñ]+(?: y [a-záéíóúñ]+)?(?: menos cuarto)? de"
    r"(?:l)? (?:la )?(?:mañana|tarde|noche|madrugada|mediodía)"
)


def _formatter() -> SpeechFormatter:
    return SpeechFormatter(FakeClock(DEMO_NOW))


def test_acceptance_example_has_no_digits_no_bullets_and_two_items() -> None:
    text = (
        "Su cita es el 2026-12-02 a las 10:00. Cuesta $40.00:\n- Limpieza\n- Resina\n- Extracción"
    )
    result = _formatter().format(text)
    assert not re.search(r"\d", result.text)
    assert "*" not in result.text
    assert not re.search(r"(?m)^\s*[-•]", result.text)
    assert "Limpieza" in result.text
    assert "Resina" in result.text
    assert "Extracción" not in result.text
    assert "entre otras opciones" in result.text
    assert "list" in result.violations


def test_strips_markdown_and_reports_violation() -> None:
    result = _formatter().format("# Horario\n**Hola** _mundo_ `código` y ~~viejo~~")
    assert result.text == "Horario Hola mundo código y viejo"
    assert "markdown" in result.violations


def test_strips_code_fences() -> None:
    result = _formatter().format("Ejemplo:\n```python\nprint(1)\n```\nFin del ejemplo.")
    assert "```" not in result.text
    assert "print" not in result.text
    assert "markdown" in result.violations


def test_converts_urls_to_spoken_domain() -> None:
    result = _formatter().format("Visite https://ceibo-dental.example para más información.")
    assert "ceibo-dental punto example" in result.text
    assert "https" not in result.text


def test_strips_emoji() -> None:
    result = _formatter().format("¡Hola! 😀 Bienvenido a la clínica 🦷.")
    assert "😀" not in result.text
    assert "🦷" not in result.text


def test_expands_abbreviations() -> None:
    result = _formatter().format(
        "La Dra. Mendoza y el Dr. Salazar atienden en Av. Ficticia, "
        "N.º 4, durante 30 min. Cuesta USD 25.00."
    )
    assert "doctora" in result.text
    assert "doctor" in result.text
    assert "avenida" in result.text
    assert "número" in result.text
    assert "minutos" in result.text
    assert "veinticinco dólares" in result.text
    assert not re.search(r"\d", result.text)


def test_bullets_become_one_spoken_sentence() -> None:
    result = _formatter().format("Opciones:\n- Limpieza\n- Resina")
    assert result.text == "Opciones: Limpieza y Resina"
    assert "list" in result.violations


def test_single_bullet_is_preserved_as_text() -> None:
    result = _formatter().format("Opciones:\n- Limpieza")
    assert result.text == "Opciones: Limpieza"


def test_numbered_list_becomes_sentence() -> None:
    result = _formatter().format("Pasos:\n1. Llegar\n2. Esperar\n3. Salir")
    assert "Llegar" in result.text
    assert "Esperar" in result.text
    assert "Salir" not in result.text
    assert "entre otras opciones" in result.text


def test_three_time_options_are_trimmed_to_two() -> None:
    result = _formatter().format(
        "Puede venir a las 08:00, a las 09:00 o a las 10:00. ¿Le parece bien?"
    )
    assert "¿Cuál prefiere?" in result.text
    assert len(TIME_WORDS.findall(result.text)) == 2
    assert "too_many_options" in result.violations


def test_two_time_options_are_kept() -> None:
    result = _formatter().format("Puede venir a las 08:00 o a las 09:00. ¿Le parece bien?")
    assert len(TIME_WORDS.findall(result.text)) == 2
    assert "too_many_options" not in result.violations
    assert "¿Cuál prefiere?" not in result.text


def test_trims_to_three_sentences_and_keeps_final_question() -> None:
    result = _formatter().format(
        "Primera oración de relleno. Segunda oración de relleno. "
        "Tercera oración de relleno. ¿Desea confirmar la cita?"
    )
    sentences = re.findall(r"[^.?!¿]+[.?!]?", result.text)
    assert result.text.rstrip().endswith("?")
    assert len([s for s in sentences if s.strip()]) <= 3
    assert "too_long" in result.violations


def test_trims_word_count_to_seventy() -> None:
    words = "palabra " * 30
    text = f"{words.strip()}. {words.strip()}. {words.strip()}. ¿Desea confirmar?"
    result = _formatter().format(text)
    assert len(result.text.split()) <= 70
    assert result.text.rstrip().endswith("?")
    assert "too_long" in result.violations


def test_exempt_skips_option_and_length_trimming() -> None:
    text = (
        "Puede venir a las 08:00, a las 09:00 o a las 10:00. "
        "Primera oración. Segunda oración. Tercera oración. Cuarta oración."
    )
    result = _formatter().format(text, exempt=True)
    assert "¿Cuál prefiere?" not in result.text
    assert result.text.count("oración") == 4
    assert not re.search(r"\d", result.text)


def test_formatter_is_idempotent() -> None:
    text = (
        "## Cita confirmada\n"
        "La Dra. Mendoza le atiende el 2026-12-02 a las 10:00 en Av. Ficticia. "
        "El costo es $40.00 y dura 45 min."
    )
    first = _formatter().format(text)
    second = _formatter().format(first.text)
    assert second.text == first.text


def test_normalizes_punctuation() -> None:
    result = _formatter().format("Hola — ¿cómo está?; espero que bien.")
    assert "—" not in result.text
    assert ";" not in result.text


def test_verbalize_times_dates_money_and_digits() -> None:
    text = (
        "El 2026-12-02 a las 10:45 cuesta $55.50; llame al +593 99 000 0911 o escriba a 2801234564."
    )
    result = verbalize_for_speech(text, DEMO_NOW.date())
    assert "miércoles dos de diciembre" in result or "mañana miércoles dos de diciembre" in result
    assert "las once menos cuarto de la mañana" in result
    assert "cincuenta y cinco dólares con cincuenta centavos" in result
    assert "más cinco nueve tres" in result
    assert "dos ocho, cero uno" in result
    assert not re.search(r"\d", result)


def test_verbalize_percentages_and_ordinals() -> None:
    result = verbalize_for_speech("El 15 % y el 1.º lugar.", DEMO_NOW.date())
    assert "quince por ciento" in result
    assert "primero" in result
    assert not re.search(r"\d", result)


def test_verbalize_large_integers_as_digits() -> None:
    result = verbalize_for_speech("Código 1234567.", DEMO_NOW.date())
    assert "uno dos tres cuatro cinco seis siete" in result


def test_verbalize_does_not_change_words() -> None:
    text = "Buenos días, ¿en qué le puedo ayudar?"
    assert verbalize_for_speech(text, DEMO_NOW.date()) == text


def test_verbalize_birthdate_words() -> None:
    result = verbalize_for_speech("Nací el 1995-03-15.", date(2026, 12, 1))
    assert "quince de marzo de mil novecientos noventa y cinco" in result


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        (Decimal("1"), "un dólar"),
        (Decimal("21"), "veintiún dólares"),
        (Decimal("0.5"), "cincuenta centavos"),
    ],
)
def test_verbalize_money_shapes(amount: Decimal, expected: str) -> None:
    assert expected in verbalize_for_speech(f"Cuesta ${amount}.", DEMO_NOW.date())


@given(st.text(alphabet="abc áéíóúñ.,;¿?¡!-*#0123456789$/:", max_size=200))
def test_format_never_crashes_and_is_total(text: str) -> None:
    result = _formatter().format(text)
    assert isinstance(result.text, str)


@given(st.text(alphabet="abc áéíóúñ.,;¿?¡!-*#0123456789$/:º°%", max_size=200))
def test_format_never_emits_digits(text: str) -> None:
    result = _formatter().format(text)
    assert not re.search(r"\d", result.text)


def test_clock_timezone_is_used() -> None:
    clock = FakeClock(DEMO_NOW.astimezone(ZoneInfo("America/Guayaquil")))
    result = SpeechFormatter(clock).format("La cita es el 2026-12-02.")
    assert "miércoles dos de diciembre" in result.text


def test_verbalize_numeric_dates_and_invalid_dates() -> None:
    assert "quince de marzo de mil novecientos noventa y cinco" in verbalize_for_speech(
        "15/03/1995", DEMO_NOW.date()
    )
    assert "quince de marzo de dos mil cinco" in verbalize_for_speech("15/03/05", DEMO_NOW.date())
    assert not re.search(r"\d", verbalize_for_speech("31/02/2020", DEMO_NOW.date()))


def test_verbalize_invalid_time_is_digit_free() -> None:
    assert not re.search(r"\d", verbalize_for_speech("99:99", DEMO_NOW.date()))


def test_trim_without_final_question() -> None:
    result = _formatter().format(
        "Primera oración de relleno. Segunda oración de relleno. "
        "Tercera oración de relleno. Cuarta oración de relleno."
    )
    assert "Cuarta" not in result.text
    assert "too_long" in result.violations


def test_trim_drops_sentences_before_a_final_question() -> None:
    words = "palabra " * 40
    text = f"{words.strip()}. {words.strip()}. ¿Confirma la cita?"
    result = _formatter().format(text)
    assert len(result.text.split()) <= 70
    assert result.text.rstrip().endswith("?")


def test_trim_single_long_sentence() -> None:
    text = " ".join(["palabra"] * 80) + "."
    result = _formatter().format(text)
    assert len(result.text.split()) <= 70
    assert "too_long" in result.violations


def test_split_sentences_helper() -> None:
    assert split_sentences("Buenos días. ¿En qué le ayudo?") == [
        "Buenos días.",
        "¿En qué le ayudo?",
    ]
