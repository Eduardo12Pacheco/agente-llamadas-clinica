"""Table and property tests for the spoken-digit parser (S18, D16)."""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

import pytest
import yaml
from hypothesis import given
from hypothesis import strategies as st

from clinic_voice_agent.domain.cedula import make_synthetic_cedula
from clinic_voice_agent.domain.speech.digits import extract_cedula, spoken_to_digits
from clinic_voice_agent.domain.speech.numbers import cedula_to_words

VECTORS: dict[str, Any] = yaml.safe_load(
    (Path(__file__).parent.parent.parent / "fixtures" / "speech_vectors.yaml").read_text(
        encoding="utf-8"
    )
)


@pytest.mark.parametrize("case", VECTORS["spoken_digits"], ids=lambda c: c["text"])
def test_spoken_to_digits_vectors(case: dict[str, Any]) -> None:
    assert spoken_to_digits(case["text"]) == case["digits"]


@pytest.mark.parametrize("case", VECTORS["extract_cedula"], ids=lambda c: c["text"])
def test_extract_cedula_vectors(case: dict[str, Any]) -> None:
    assert extract_cedula(case["text"]) == case["digits"]


@given(st.integers(min_value=0, max_value=10_000))
def test_cedula_round_trip(seed: int) -> None:
    cedula = make_synthetic_cedula(random.Random(seed))  # noqa: S311 - deterministic test data
    assert spoken_to_digits(cedula_to_words(cedula)) == cedula


def test_extract_cedula_digit_by_digit() -> None:
    assert extract_cedula(
        "no, mi cédula es dos ocho cero uno dos tres cuatro cinco seis cuatro"
    ) == ("2801234564")
    assert spoken_to_digits("") == ""


def test_doble_without_digit_is_ignored() -> None:
    assert spoken_to_digits("doble") == ""
    assert spoken_to_digits("doble hola") == ""
