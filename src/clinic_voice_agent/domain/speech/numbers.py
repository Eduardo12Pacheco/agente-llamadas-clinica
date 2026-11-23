"""Spanish (Ecuador) number verbalization and parsing (S16, D16).

The number core is a deliberate port of the reference implementation in D16 so
that generated speech, read-backs and tests all agree byte for byte.
"""

from __future__ import annotations

import unicodedata
from decimal import ROUND_HALF_UP, Decimal

_UNITS = (
    "cero",
    "uno",
    "dos",
    "tres",
    "cuatro",
    "cinco",
    "seis",
    "siete",
    "ocho",
    "nueve",
    "diez",
    "once",
    "doce",
    "trece",
    "catorce",
    "quince",
    "dieciséis",
    "diecisiete",
    "dieciocho",
    "diecinueve",
    "veinte",
    "veintiuno",
    "veintidós",
    "veintitrés",
    "veinticuatro",
    "veinticinco",
    "veintiséis",
    "veintisiete",
    "veintiocho",
    "veintinueve",
)

_TENS = {
    3: "treinta",
    4: "cuarenta",
    5: "cincuenta",
    6: "sesenta",
    7: "setenta",
    8: "ochenta",
    9: "noventa",
}

_HUND = {
    1: "ciento",
    2: "doscientos",
    3: "trescientos",
    4: "cuatrocientos",
    5: "quinientos",
    6: "seiscientos",
    7: "setecientos",
    8: "ochocientos",
    9: "novecientos",
}

_FORMS = frozenset({"uno", "un", "una"})

_MAX_NUMBER = 999_999
_MAX_DIGIT_GROUP = 10
_SMALL_LIMIT = 30
_APOCOPE_ONE = 21
_HUNDRED = 100
_MAX_DAY_OF_MONTH = 31

_DIGIT_WORDS = tuple(_UNITS[:10])


def _fold(text: str) -> str:
    """Lower-case and strip combining accents (``veintiún`` -> ``veintiun``)."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).lower()


def _small(n: int, form: str) -> str:
    """Verbalize 1..99 with the requested apocope/feminine form."""
    if n < _SMALL_LIMIT:
        if n == 1:
            return form
        if n == _APOCOPE_ONE:
            return {"uno": "veintiuno", "un": "veintiún", "una": "veintiuna"}[form]
        return _UNITS[n]
    tens, unit = divmod(n, 10)
    return _TENS[tens] if unit == 0 else f"{_TENS[tens]} y {form if unit == 1 else _UNITS[unit]}"


def _below_1000(n: int, form: str) -> str:
    """Verbalize 1..999."""
    if n == _HUNDRED:
        return "cien"
    hundreds, rest = divmod(n, 100)
    parts: list[str] = []
    if hundreds:
        word = _HUND[hundreds]
        if form == "una" and hundreds != 1:
            word = word.replace("ientos", "ientas")
        parts.append(word)
    if rest:
        parts.append(_small(rest, form))
    return " ".join(parts)


def number_to_words(n: int, *, form: str = "uno") -> str:
    """Verbalize ``0 <= n < 1_000_000`` in Spanish.

    ``form`` selects the apocope used when the number ends in one: ``un`` for
    masculine nouns (``veintiún dólares``) and ``una`` for feminine ones.
    """
    if form not in _FORMS:
        raise ValueError(f"unsupported form: {form!r}")
    if not isinstance(n, int) or not 0 <= n <= _MAX_NUMBER:
        raise ValueError(f"number out of range: {n!r}")
    if n == 0:
        return "cero"
    thousands, rest = divmod(n, 1000)
    parts: list[str] = []
    if thousands:
        parts.append("mil" if thousands == 1 else f"{_below_1000(thousands, 'un')} mil")
    if rest:
        parts.append(_below_1000(rest, form))
    return " ".join(parts)


def _number_word_values() -> dict[str, int]:
    values: dict[str, int] = {}
    for index, word in enumerate(_UNITS):
        values[_fold(word)] = index
    values["un"] = 1
    values["una"] = 1
    values["veintiun"] = 21
    values["veintiuna"] = 21
    for tens, word in _TENS.items():
        values[_fold(word)] = tens * 10
    for hundreds, word in _HUND.items():
        values[_fold(word)] = hundreds * 100
        values[_fold(word.replace("ientos", "ientas"))] = hundreds * 100
    values["cien"] = 100
    return values


_NUMBER_WORDS = _number_word_values()


def words_to_number(text: str) -> int | None:
    """Parse a Spanish number written in words.

    Returns ``None`` when any token is not a recognized number word. ``y`` and
    commas are ignored; ``mil`` multiplies the current accumulator.
    """
    tokens = _fold(text).replace(",", " ").split()
    if not tokens:
        return None
    total = 0
    current = 0
    for word in tokens:
        if word == "y":
            continue
        if word == "mil":
            total += max(current, 1) * 1000
            current = 0
            continue
        value = _NUMBER_WORDS.get(word)
        if value is None:
            return None
        current += value
    return total + current


def ordinal_day(n: int) -> str:
    """Day-of-month wording: day 1 is ``primero``, the rest are cardinal."""
    if not 1 <= n <= _MAX_DAY_OF_MONTH:
        raise ValueError(f"day out of range: {n!r}")
    return "primero" if n == 1 else number_to_words(n)


def money_to_words(amount: Decimal) -> str:
    """Verbalize a USD amount, e.g. ``55.50`` -> ``... con cincuenta centavos``."""
    if amount < 0:
        raise ValueError("amount must not be negative")
    total_cents = int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    dollars, cents = divmod(total_cents, 100)
    parts: list[str] = []
    if dollars:
        noun = "dólar" if dollars == 1 else "dólares"
        parts.append(f"{number_to_words(dollars, form='un')} {noun}")
    if cents:
        noun = "centavo" if cents == 1 else "centavos"
        parts.append(f"{number_to_words(cents, form='un')} {noun}")
    return " con ".join(parts) if parts else "cero dólares"


def digits_to_words(digits: str, group: int = 0) -> str:
    """Read digits one by one, optionally pausing (``, ``) every ``group`` digits."""
    if group < 0 or group > _MAX_DIGIT_GROUP:
        raise ValueError(f"invalid group size: {group!r}")
    clean = "".join(char for char in digits if char in "0123456789")
    if not clean:
        return ""
    if group == 0:
        return " ".join(_DIGIT_WORDS[int(char)] for char in clean)
    chunks = [clean[start : start + group] for start in range(0, len(clean), group)]
    return ", ".join(" ".join(_DIGIT_WORDS[int(char)] for char in chunk) for chunk in chunks)


def phone_to_words(phone: str) -> str:
    """Read a phone number digit by digit in groups of three."""
    stripped = phone.strip()
    prefix = "más " if stripped.startswith("+") else ""
    return prefix + digits_to_words(stripped, group=3)


def cedula_to_words(cedula: str) -> str:
    """Read a cédula digit by digit in pairs, with comma pauses (D16)."""
    return digits_to_words(cedula, group=2)
