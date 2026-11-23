"""Spoken-digit parsing for cédulas and keypad entry (S18, D16)."""

from __future__ import annotations

import unicodedata

_DIGIT_VALUES = {
    "cero": 0,
    "uno": 1,
    "dos": 2,
    "tres": 3,
    "cuatro": 4,
    "cinco": 5,
    "seis": 6,
    "siete": 7,
    "ocho": 8,
    "nueve": 9,
}

_TEEN_VALUES = {
    "diez": 10,
    "once": 11,
    "doce": 12,
    "trece": 13,
    "catorce": 14,
    "quince": 15,
    "dieciseis": 16,
    "diecisiete": 17,
    "dieciocho": 18,
    "diecinueve": 19,
    "veinte": 20,
    "veintiuno": 21,
    "veintidos": 22,
    "veintitres": 23,
    "veinticuatro": 24,
    "veinticinco": 25,
    "veintiseis": 26,
    "veintisiete": 27,
    "veintiocho": 28,
    "veintinueve": 29,
}

_TENS_VALUES = {
    "treinta": 30,
    "cuarenta": 40,
    "cincuenta": 50,
    "sesenta": 60,
    "setenta": 70,
    "ochenta": 80,
    "noventa": 90,
}

_SEPARATORS = ",.;:-_/"
_CEDULA_LENGTH = 10


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    folded = "".join(char for char in decomposed if not unicodedata.combining(char))
    return folded.lower()


def _tokens(text: str) -> list[str]:
    cleaned = "".join(" " if char in _SEPARATORS else char for char in _fold(text))
    return cleaned.split()


def _is_digits(token: str) -> bool:
    return bool(token) and all(char in "0123456789" for char in token)


def spoken_to_digits(text: str) -> str:
    """Parse spoken digits (``dos ocho`` / ``veintiocho`` / ``doble cero``) to a string."""
    tokens = _tokens(text)
    result: list[str] = []
    index = 0
    while index < len(tokens):
        word = tokens[index]
        if word == "doble":
            following = tokens[index + 1] if index + 1 < len(tokens) else ""
            if following in _DIGIT_VALUES:
                result.append(str(_DIGIT_VALUES[following]) * 2)
                index += 2
                continue
            index += 1
            continue
        if _is_digits(word):
            result.append(word)
            index += 1
            continue
        if word in _DIGIT_VALUES:
            result.append(str(_DIGIT_VALUES[word]))
            index += 1
            continue
        if word in _TEEN_VALUES:
            result.append(str(_TEEN_VALUES[word]))
            index += 1
            continue
        if word in _TENS_VALUES:
            value = _TENS_VALUES[word]
            if (
                index + 2 < len(tokens)
                and tokens[index + 1] == "y"
                and tokens[index + 2] in _DIGIT_VALUES
            ):
                value += _DIGIT_VALUES[tokens[index + 2]]
                index += 3
            else:
                index += 1
            result.append(str(value))
            continue
        index += 1
    return "".join(result)


def extract_cedula(text: str) -> str | None:
    """Return the spoken digits only when the utterance is exactly one 10-digit cédula."""
    digits = spoken_to_digits(text)
    return digits if len(digits) == _CEDULA_LENGTH else None
