"""Table and property tests for the Ecuadorian cédula validator (S5)."""

from __future__ import annotations

import random

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clinic_voice_agent.domain.cedula import (
    cedula_check_digit,
    make_synthetic_cedula,
    normalize_cedula,
    validate_cedula,
)

VALID_NATURAL_CEDULAS = ["1710034065", "0926687856"]
SYNTHETIC_CEDULA = "2801234564"


@pytest.mark.parametrize("cedula", VALID_NATURAL_CEDULAS)
def test_valid_natural_cedulas(cedula: str) -> None:
    assert validate_cedula(cedula, allow_synthetic=False) is True


def test_synthetic_province_requires_the_flag() -> None:
    assert validate_cedula(SYNTHETIC_CEDULA, allow_synthetic=True) is True
    assert validate_cedula(SYNTHETIC_CEDULA, allow_synthetic=False) is False
    assert validate_cedula("2801234567", allow_synthetic=True) is False


def test_check_digit_matches_the_algorithm() -> None:
    assert cedula_check_digit("171003406") == 5
    assert cedula_check_digit("092668785") == 6
    assert cedula_check_digit("280123456") == 4


@pytest.mark.parametrize(
    "value",
    [
        "",
        "123",
        "171003406",
        "17100340655",
        "17100340a5",
        "2501234564",  # province out of range
        "3101234564",  # province out of range
        "0012345678",  # province 00
        "1761234562",  # third digit > 5 (not a natural person)
        "1710034066",  # wrong check digit
    ],
)
def test_invalid_inputs(value: str) -> None:
    assert validate_cedula(value, allow_synthetic=True) is False


def test_check_digit_rejects_wrong_length() -> None:
    with pytest.raises(ValueError, match="first nine"):
        cedula_check_digit("123")
    with pytest.raises(ValueError, match="first nine"):
        cedula_check_digit("17100340655")


def test_normalize_cedula_keeps_only_digits() -> None:
    assert normalize_cedula(" 171-003-4065 ") == "1710034065"
    assert normalize_cedula("28.012.345.64") == "2801234564"
    assert normalize_cedula("sin numeros") == ""


def test_make_synthetic_cedula_shape() -> None:
    rng = random.Random(20261122)  # noqa: S311 - deterministic synthetic data
    for _ in range(200):
        cedula = make_synthetic_cedula(rng)
        assert len(cedula) == 10
        assert cedula.isdigit()
        assert cedula[:2] == "28"
        assert int(cedula[2]) <= 5
        assert validate_cedula(cedula, allow_synthetic=True)
        assert not validate_cedula(cedula, allow_synthetic=False)


def test_make_synthetic_cedula_is_deterministic_for_a_seed() -> None:
    def sample() -> list[str]:
        rng = random.Random(20261122)  # noqa: S311 - deterministic synthetic data
        return [make_synthetic_cedula(rng) for _ in range(5)]

    first = sample()
    second = sample()
    assert first == second
    assert len(set(first)) == 5


@given(st.randoms(use_true_random=False))
def test_property_synthetic_round_trip(rng: random.Random) -> None:
    cedula = make_synthetic_cedula(rng)
    assert validate_cedula(cedula, allow_synthetic=True)
    assert not validate_cedula(cedula, allow_synthetic=False)


@given(st.randoms(use_true_random=False))
def test_property_any_single_digit_mutation_is_invalid(rng: random.Random) -> None:
    cedula = make_synthetic_cedula(rng)
    for index in range(10):
        for replacement in "0123456789":
            if replacement == cedula[index]:
                continue
            mutated = cedula[:index] + replacement + cedula[index + 1 :]
            assert not validate_cedula(mutated, allow_synthetic=True)


@given(st.integers(min_value=1, max_value=24), st.integers(min_value=0, max_value=9))
def test_property_check_digit_is_a_digit(province: int, last: int) -> None:
    body = f"{province:02d}0{last}00000"
    digit = cedula_check_digit(body)
    assert 0 <= digit <= 9
    assert validate_cedula(f"{body}{digit}", allow_synthetic=False)
