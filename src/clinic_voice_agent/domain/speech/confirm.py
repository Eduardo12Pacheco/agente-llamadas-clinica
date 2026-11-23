"""Confirmation and goodbye classification for deterministic read-backs (S18, D16)."""

from __future__ import annotations

import re
from typing import Literal

from clinic_voice_agent.domain.speech.asr_normalize import fold_accents

Confirmation = Literal["yes", "no", "unknown"]

_AFFIRMATIVE_PHRASES: tuple[tuple[str, ...], ...] = (
    ("si",),
    ("claro",),
    ("correcto",),
    ("exacto",),
    ("asi", "es"),
    ("confirmo",),
    ("de", "acuerdo"),
    ("dale",),
    ("ok",),
    ("listo",),
    ("perfecto",),
    ("esta", "bien"),
    ("efectivamente",),
)

_NEGATIVE_PHRASES: tuple[tuple[str, ...], ...] = (
    ("no",),
    ("incorrecto",),
    ("negativo",),
    ("equivocado",),
    ("mal",),
    ("error",),
    ("cambiar",),
)

_TOKEN = re.compile(r"[a-záéíóúüñ]+|,")
_GOODBYES = (
    "eso es todo",
    "nada mas",
    "hasta luego",
    "adios",
    "chao",
    "nos vemos",
    "buen dia",
    "que tenga buen dia",
)


def _tokenize(text: str) -> list[str]:
    folded = fold_accents(text).lower()
    return _TOKEN.findall(folded)


def _matches(tokens: list[str], phrase: tuple[str, ...]) -> list[int]:
    size = len(phrase)
    return [
        index
        for index in range(len(tokens) - size + 1)
        if tuple(tokens[index : index + size]) == phrase
    ]


def _is_negated(tokens: list[str], start: int) -> bool:
    """Detect ``no`` immediately before an affirmative, unless a comma separates them."""
    for offset in (1, 2):
        index = start - offset
        if index < 0:
            break
        if tokens[index] == "no":
            return True
        if tokens[index] == ",":
            break
    return False


def classify_confirmation(text: str) -> Confirmation:
    """Return ``yes``, ``no`` or ``unknown`` for a caller's yes/no answer."""
    tokens = _tokenize(text)
    if not tokens or "no se" in " ".join(tokens):
        return "unknown"
    affirmative = False
    for phrase in _AFFIRMATIVE_PHRASES:
        for start in _matches(tokens, phrase):
            if not _is_negated(tokens, start):
                affirmative = True
    negative = any(_matches(tokens, phrase) for phrase in _NEGATIVE_PHRASES)
    if affirmative and negative:
        return "unknown"
    if affirmative:
        return "yes"
    if negative:
        return "no"
    return "unknown"


def is_goodbye(text: str) -> bool:
    """Detect a caller closing the conversation."""
    folded = fold_accents(text).lower()
    canonical = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", folded)).strip()
    return any(phrase in canonical for phrase in _GOODBYES)
