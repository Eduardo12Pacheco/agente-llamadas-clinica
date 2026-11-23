"""Spanish abbreviation expansion for spoken replies (S17, D17)."""

from __future__ import annotations

import re

_ABBREVIATIONS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bDra\.", re.IGNORECASE), "doctora"),
    (re.compile(r"\bDr\.", re.IGNORECASE), "doctor"),
    (re.compile(r"\bSra\.", re.IGNORECASE), "señora"),
    (re.compile(r"\bSr\.", re.IGNORECASE), "señor"),
    (re.compile(r"\bAv\.", re.IGNORECASE), "avenida"),
    (re.compile(r"\bN\.\s*[º°]", re.IGNORECASE), "número"),
    (re.compile(r"\bN[º°]", re.IGNORECASE), "número"),
    (re.compile(r"\bmin\.?(?=\s|$)", re.IGNORECASE), "minutos"),
)

_CURRENCY_PREFIX = re.compile(r"(?:USD|\$)\s*(\d+(?:[.,]\d{1,2})?)", re.IGNORECASE)
_CURRENCY_SUFFIX = re.compile(r"(\d+(?:[.,]\d{1,2})?)\s*USD\b", re.IGNORECASE)


def expand_abbreviations(text: str) -> str:
    """Expand the abbreviations listed in D17 and move currency markers after amounts."""
    result = _CURRENCY_PREFIX.sub(r"\1 dólares", text)
    result = _CURRENCY_SUFFIX.sub(r"\1 dólares", result)
    for pattern, replacement in _ABBREVIATIONS:
        result = pattern.sub(replacement, result)
    return result
