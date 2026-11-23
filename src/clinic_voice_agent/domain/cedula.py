"""Ecuadorian cédula validation and deterministic synthetic generation (S5).

The synthetic range uses province ``28``, which no real Ecuadorian province
uses. It is only accepted when the caller explicitly enables synthetic data.
"""

from __future__ import annotations

import random

PROVINCE_CODES = frozenset([f"{code:02d}" for code in range(1, 25)] + ["30"])
SYNTHETIC_PROVINCE = "28"
CEDULA_LENGTH = 10
CHECK_COEFFICIENTS = (2, 1, 2, 1, 2, 1, 2, 1, 2)
PRODUCT_DIGIT_LIMIT = 9
NATURAL_PERSON_MAX_THIRD_DIGIT = 5


def normalize_cedula(text: str) -> str:
    """Return the digits of ``text`` with every separator removed."""
    return "".join(character for character in text if character.isdigit())


def cedula_check_digit(first_nine: str) -> int:
    """Compute the modulo-10 check digit of the first nine digits."""
    if len(first_nine) != CEDULA_LENGTH - 1 or not first_nine.isdigit():
        raise ValueError("the first nine cédula digits must be numeric")
    total = 0
    for digit, coefficient in zip(first_nine, CHECK_COEFFICIENTS, strict=True):
        product = int(digit) * coefficient
        total += product - PRODUCT_DIGIT_LIMIT if product > PRODUCT_DIGIT_LIMIT else product
    return (10 - total % 10) % 10


def validate_cedula(cedula: str, *, allow_synthetic: bool) -> bool:
    """Validate a 10-digit cédula, optionally accepting province ``28``."""
    if len(cedula) != CEDULA_LENGTH or not cedula.isdigit():
        return False
    province = cedula[:2]
    if province == SYNTHETIC_PROVINCE:
        if not allow_synthetic:
            return False
    elif province not in PROVINCE_CODES:
        return False
    if int(cedula[2]) > NATURAL_PERSON_MAX_THIRD_DIGIT:
        return False
    return cedula_check_digit(cedula[:9]) == int(cedula[9])


def make_synthetic_cedula(rng: random.Random) -> str:
    """Generate a valid cédula in the reserved synthetic province ``28``."""
    body = f"{SYNTHETIC_PROVINCE}{rng.randint(0, 5)}{rng.randint(0, 999_999):06d}"
    return f"{body}{cedula_check_digit(body)}"
