"""Table and property tests for Spanish number verbalization (S16, D16)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml
from hypothesis import given
from hypothesis import strategies as st

from clinic_voice_agent.domain.speech.numbers import (
    cedula_to_words,
    digits_to_words,
    money_to_words,
    number_to_words,
    ordinal_day,
    phone_to_words,
    words_to_number,
)

VECTORS: dict[str, Any] = yaml.safe_load(
    (Path(__file__).parent.parent.parent / "fixtures" / "speech_vectors.yaml").read_text(
        encoding="utf-8"
    )
)


@pytest.mark.parametrize("case", VECTORS["numbers"], ids=lambda c: str(c["n"]))
def test_number_to_words_vectors(case: dict[str, Any]) -> None:
    assert number_to_words(case["n"]) == case["words"]


@pytest.mark.parametrize("case", VECTORS["number_forms"], ids=lambda c: f"{c['n']}-{c['form']}")
def test_number_to_words_forms(case: dict[str, Any]) -> None:
    assert number_to_words(case["n"], form=case["form"]) == case["words"]


@pytest.mark.parametrize("case", VECTORS["words_to_number"], ids=lambda c: c["text"])
def test_words_to_number_vectors(case: dict[str, Any]) -> None:
    assert words_to_number(case["text"]) == case["value"]


@pytest.mark.parametrize("case", VECTORS["money"], ids=lambda c: c["amount"])
def test_money_to_words_vectors(case: dict[str, Any]) -> None:
    assert money_to_words(Decimal(case["amount"])) == case["words"]


@pytest.mark.parametrize("case", VECTORS["digits"], ids=lambda c: f"{c['digits']}-{c['group']}")
def test_digits_to_words_vectors(case: dict[str, Any]) -> None:
    assert digits_to_words(case["digits"], group=case["group"]) == case["words"]


@pytest.mark.parametrize("case", VECTORS["phones"], ids=lambda c: c["phone"])
def test_phone_to_words_vectors(case: dict[str, Any]) -> None:
    assert phone_to_words(case["phone"]) == case["words"]


@pytest.mark.parametrize("case", VECTORS["cedulas"], ids=lambda c: c["cedula"])
def test_cedula_to_words_vectors(case: dict[str, Any]) -> None:
    assert cedula_to_words(case["cedula"]) == case["words"]


def test_number_out_of_range_raises() -> None:
    with pytest.raises(ValueError, match="number out of range"):
        number_to_words(1_000_000)
    with pytest.raises(ValueError, match="number out of range"):
        number_to_words(-1)


def test_ordinal_day() -> None:
    assert ordinal_day(1) == "primero"
    assert ordinal_day(2) == "dos"
    assert ordinal_day(31) == "treinta y uno"
    with pytest.raises(ValueError, match="day out of range"):
        ordinal_day(0)


@given(st.integers(min_value=0, max_value=3000))
def test_round_trip_small_numbers(n: int) -> None:
    assert words_to_number(number_to_words(n)) == n


@given(st.integers(min_value=0, max_value=999_999))
def test_round_trip_sampled_numbers(n: int) -> None:
    assert words_to_number(number_to_words(n)) == n


@given(st.integers(min_value=0, max_value=999_999))
def test_round_trip_with_feminine_form(n: int) -> None:
    assert words_to_number(number_to_words(n, form="una")) == n


def test_invalid_form_and_group_raise() -> None:
    with pytest.raises(ValueError, match="unsupported form"):
        number_to_words(5, form="dos")
    with pytest.raises(ValueError, match="invalid group size"):
        digits_to_words("12", group=99)


def test_words_to_number_empty_and_negative_money() -> None:
    assert words_to_number("") is None
    assert words_to_number("   ") is None
    with pytest.raises(ValueError, match="must not be negative"):
        money_to_words(Decimal("-1.00"))
