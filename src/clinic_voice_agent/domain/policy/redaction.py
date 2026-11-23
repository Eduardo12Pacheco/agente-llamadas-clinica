"""PII redaction for logs, traces and transcript views (S14, D22).

The redactor is deliberately total and idempotent: it must never raise on
arbitrary Unicode and running it twice must not change its output.
"""

from __future__ import annotations

import re

from clinic_voice_agent.domain.cedula import normalize_cedula

_API_KEY = re.compile(r"sk-[A-Za-z0-9_-]{20,}")

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

# Ecuadorian phone shapes: +593 / 593 / 0 / (0) followed by an area code and
# 7-8 more digits, with optional spaces, dots, dashes or parentheses.
_PHONE = re.compile(r"(?<!\d)(?:\+?593[\s.-]?|\(?0)\(?\d{1,2}\)?(?:[\s.-]?\d){7,8}(?!\d)")

# Ten digits with optional separators between them (cédula).
_CEDULA = re.compile(r"(?<!\d)(?:\d[\s.-]?){9}\d(?!\d)")

_DATE_ISO = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_DATE_NUMERIC = re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b")

_MONTHS = "enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre"
_DAY_WORDS = (
    r"primero|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|"
    r"trece|catorce|quince|diecis[eé]is|diecisiete|dieciocho|diecinueve|veinte|"
    r"veintiuno|veintid[oó]s|veintitr[eé]s|veinticuatro|veinticinco|veintis[eé]is|"
    r"veintisiete|veintiocho|veintinueve|treinta(?: y uno)?"
)
_DATE_SPOKEN = re.compile(
    r"\b(?:\d{1,2}|" + _DAY_WORDS + r")\s+de\s+(?:" + _MONTHS + r")\s+de\s+\d{2,4}\b",
    re.IGNORECASE,
)

# Six or more consecutive spoken digit words ("dos, ocho, cero...").
_DIGIT_WORDS = r"cero|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|doble"
_DIGIT_RUN = re.compile(
    r"\b(?:(?:" + _DIGIT_WORDS + r")\b[\s,.-]*){6,}",
    re.IGNORECASE,
)

_MASK_KEEP_NUMBERS = 4

_PII_PATTERNS = (
    _API_KEY,
    _EMAIL,
    _PHONE,
    _CEDULA,
    _DATE_ISO,
    _DATE_NUMERIC,
    _DATE_SPOKEN,
    _DIGIT_RUN,
)


def redact(text: str) -> str:
    """Replace every recognized personal identifier with a typed placeholder."""
    result = _API_KEY.sub("[REDACTED_KEY]", text)
    result = _EMAIL.sub("[EMAIL]", result)
    result = _PHONE.sub("[TELÉFONO]", result)
    result = _CEDULA.sub("[CÉDULA]", result)
    result = _DATE_ISO.sub("[FECHA]", result)
    result = _DATE_NUMERIC.sub("[FECHA]", result)
    result = _DATE_SPOKEN.sub("[FECHA]", result)
    return _DIGIT_RUN.sub("[NÚMERO]", result)


def contains_pii(text: str) -> bool:
    """Return whether ``text`` contains any value the redactor would replace."""
    return any(pattern.search(text) is not None for pattern in _PII_PATTERNS)


def mask_cedula(cedula: str) -> str:
    """Mask a cédula as ``28******64`` for UI display."""
    if len(cedula) <= _MASK_KEEP_NUMBERS:
        return "*" * len(cedula)
    return f"{cedula[:2]}{'*' * (len(cedula) - _MASK_KEEP_NUMBERS)}{cedula[-2:]}"


def mask_phone(phone: str) -> str:
    """Keep only the last four digits of a phone number for UI display."""
    digits = normalize_cedula(phone)
    if len(digits) <= _MASK_KEEP_NUMBERS:
        return "*" * len(digits)
    return f"{'*' * (len(digits) - _MASK_KEEP_NUMBERS)}{digits[-_MASK_KEEP_NUMBERS:]}"
