"""Voice-style formatting pipeline for every outgoing sentence (S17, S19, D17)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, time
from decimal import Decimal, InvalidOperation

from clinic_voice_agent.domain.clock import Clock
from clinic_voice_agent.domain.speech.abbreviations import expand_abbreviations
from clinic_voice_agent.domain.speech.datetime_es import date_to_words, time_to_words
from clinic_voice_agent.domain.speech.numbers import (
    cedula_to_words,
    digits_to_words,
    money_to_words,
    number_to_words,
    phone_to_words,
)
from clinic_voice_agent.domain.speech.segmenter import SentenceSegmenter

_MAX_SENTENCES = 3
_MAX_WORDS = 70
_MIN_OPTIONS = 3
_ORDINAL_LIMIT = 10
_TWO_ITEMS = 2
_MAX_SPOKEN_NUMBER = 999_999
_CENTURY_CUTOFF = 100
_MAX_HOUR = 23
_MAX_MINUTE = 59

_FORMATTED_VIOLATIONS = frozenset({"markdown", "list", "too_many_options", "too_long"})

_CODE_FENCE = re.compile(r"```.*?```", re.DOTALL)
_INLINE_CODE = re.compile(r"`([^`]*)`")
_HEADING = re.compile(r"(?m)^\s{0,3}#{1,6}\s*")
_BLOCKQUOTE = re.compile(r"(?m)^\s*>\s?")
_EMPHASIS = (
    re.compile(r"\*\*(.+?)\*\*", re.DOTALL),
    re.compile(r"__(.+?)__", re.DOTALL),
    re.compile(r"~~(.+?)~~", re.DOTALL),
    re.compile(r"\*(.+?)\*", re.DOTALL),
    re.compile(r"(?<!\w)_(.+?)_(?!\w)", re.DOTALL),
)
_EMOJI = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u2B00-\u2BFF]")
_URL = re.compile(r"https?://([^/\s]+)(?:/\S*)?")
_BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+(.*)$")
_TIME_WORDS = re.compile(
    r"\b(?:a\s+)?las?\s+[a-záéíóúñ]+"
    r"(?:\s+y\s+[a-záéíóúñ]+)*"
    r"(?:\s+menos cuarto)?"
    r"\s+de(?:l)?\s+(?:la\s+)?(?:mañana|tarde|noche|madrugada|mediodía)"
)
_SENTENCE_SPLIT = re.compile(r"(?<=[.?!…])\s+")

_PERCENT = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")
_ORDINAL = re.compile(r"(?<!\d)(\d{1,2})\.?\s*[º°]")
_TIME_A_LAS = re.compile(r"\ba\s+las?\s+(\d{1,2}):(\d{2})(?!\d)", re.IGNORECASE)
_TIME_LAS = re.compile(r"\blas?\s+(\d{1,2}):(\d{2})(?!\d)", re.IGNORECASE)
_TIME = re.compile(r"(?<!\d)(\d{1,2}):(\d{2})(?!\d)")
_ISO_DATE = re.compile(r"(?:\bel\s+)?(\d{4})-(\d{2})-(\d{2})(?!\d)", re.IGNORECASE)
_NUMERIC_DATE = re.compile(r"(?:\bel\s+)?(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})(?!\d)", re.IGNORECASE)
_MONEY_PREFIX = re.compile(r"\$\s*(\d+(?:[.,]\d{1,2})?)")
_MONEY_SUFFIX = re.compile(r"(\d+(?:[.,]\d{1,2})?)\s*(?:USD|dólares|dolares)\b", re.IGNORECASE)
_PHONE = re.compile(r"\+\s?593(?:[\s.-]?\d){8,9}(?!\d)")
_PAREN_PHONE = re.compile(r"\(\d{2,3}\)\s*\d{3}[\s.-]?\d{4}(?!\d)")
_CEDULA = re.compile(r"(?<!\d)(?:\d[\s.-]?){9}\d(?!\d)")
_INTEGER = re.compile(r"(?<![\d:/\-])\b\d+\b(?![:/\-])")

_ORDINALS = {
    1: "primero",
    2: "segundo",
    3: "tercero",
    4: "cuarto",
    5: "quinto",
    6: "sexto",
    7: "séptimo",
    8: "octavo",
    9: "noveno",
    10: "décimo",
}

_CENTURY_CUTOFF = 100


@dataclass(frozen=True)
class FormattedSpeech:
    """Spoken text plus the style violations that had to be corrected."""

    text: str
    violations: tuple[str, ...] = ()


def _strip_markdown(text: str) -> tuple[str, bool]:
    found = False
    if _CODE_FENCE.search(text):
        found = True
        text = _CODE_FENCE.sub(" ", text)
    if "`" in text:
        found = True
        text = _INLINE_CODE.sub(r"\1", text)
    if _HEADING.search(text) or _BLOCKQUOTE.search(text):
        found = True
        text = _HEADING.sub("", text)
        text = _BLOCKQUOTE.sub("", text)
    for pattern in _EMPHASIS:
        if pattern.search(text):
            found = True
            text = pattern.sub(r"\1", text)
    text = _URL.sub(lambda match: match.group(1).replace(".", " punto "), text)
    return _EMOJI.sub("", text), found


def _convert_lists(text: str) -> tuple[str, bool]:
    lines = text.splitlines()
    output: list[str] = []
    items: list[str] = []
    found = False

    def flush() -> None:
        nonlocal found
        if not items:
            return
        found = True
        if len(items) == 1:
            output.append(items[0])
        elif len(items) == _TWO_ITEMS:
            output.append(f"{items[0]} y {items[1]}")
        else:
            output.append(f"{items[0]}, {items[1]}, entre otras opciones")
        items.clear()

    for line in lines:
        match = _BULLET.match(line)
        if match is not None:
            items.append(match.group(1).strip())
            continue
        flush()
        output.append(line)
    flush()
    return " ".join(part.strip() for part in output if part.strip()), found


def _parse_amount(raw: str) -> Decimal | None:
    try:
        return Decimal(raw.replace(",", "."))
    except InvalidOperation:
        return None


def _money(raw: str) -> str:
    amount = _parse_amount(raw)
    if amount is None:
        return raw
    return money_to_words(amount)


def _integer_words(value: int) -> str:
    if 0 <= value <= _MAX_SPOKEN_NUMBER:
        return number_to_words(value)
    return digits_to_words(str(value))


def _ordinal(value: int) -> str:
    return _ORDINALS.get(value, number_to_words(value))


def _pivot_year(year: int, today: date | None) -> int:
    if year >= _CENTURY_CUTOFF:
        return year
    cutoff = (today.year % _CENTURY_CUTOFF) if today is not None else 26
    return 1900 + year if year > cutoff else 2000 + year


def _spoken_date(year: int, month: int, day: int, today: date | None) -> str | None:
    try:
        parsed = date(year, month, day)
    except ValueError:
        return None
    return date_to_words(parsed, today)


def verbalize_for_speech(text: str, today: date | None = None) -> str:
    """Rewrite digits, times, dates, money, phones and cédulas as spoken Spanish."""
    result = _PERCENT.sub(
        lambda match: f"{_integer_words(int(match.group(1).split('.')[0]))} por ciento",
        text,
    )
    result = _ORDINAL.sub(lambda match: _ordinal(int(match.group(1))), result)

    def spoken_time(match: re.Match[str]) -> str:
        hour, minute = int(match.group(1)), int(match.group(2))
        if hour > _MAX_HOUR or minute > _MAX_MINUTE:
            return match.group(0)
        return time_to_words(time(hour, minute))

    result = _TIME_A_LAS.sub(lambda match: f"a {spoken_time(match)}", result)
    result = _TIME_LAS.sub(spoken_time, result)
    result = _TIME.sub(spoken_time, result)

    def replace_iso(match: re.Match[str]) -> str:
        spoken = _spoken_date(int(match.group(1)), int(match.group(2)), int(match.group(3)), today)
        return spoken if spoken is not None else match.group(0)

    result = _ISO_DATE.sub(replace_iso, result)

    def replace_numeric(match: re.Match[str]) -> str:
        year = _pivot_year(int(match.group(3)), today)
        spoken = _spoken_date(year, int(match.group(2)), int(match.group(1)), today)
        return spoken if spoken is not None else match.group(0)

    result = _NUMERIC_DATE.sub(replace_numeric, result)
    result = _MONEY_PREFIX.sub(lambda match: _money(match.group(1)), result)
    result = _MONEY_SUFFIX.sub(lambda match: _money(match.group(1)), result)
    result = _PHONE.sub(lambda match: phone_to_words(match.group(0)), result)
    result = _PAREN_PHONE.sub(lambda match: phone_to_words(match.group(0)), result)
    result = _CEDULA.sub(lambda match: cedula_to_words(match.group(0)), result)
    return _INTEGER.sub(lambda match: _integer_words(int(match.group(0))), result)


def _split_sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_SPLIT.split(text.strip()) if part.strip()]


def _is_question(sentence: str) -> bool:
    return sentence.rstrip().endswith("?")


def _limit_time_options(sentence: str) -> tuple[str, bool]:
    matches = list(_TIME_WORDS.finditer(sentence))
    if len(matches) < _MIN_OPTIONS:
        return sentence, False
    result = sentence
    for match in reversed(matches[2:]):
        result = result[: match.start()] + result[match.end() :]
    result = re.sub(r"\s+(?:o|y)\s*([.,;?!])", r"\1", result)
    result = re.sub(r"\s+([.,;?!])", r"\1", result)
    result = re.sub(r"\s{2,}", " ", result).strip()
    if not result.endswith("¿Cuál prefiere?"):
        result = f"{result} ¿Cuál prefiere?"
    return result, True


def _trim_sentences(sentences: list[str]) -> tuple[str, bool]:
    trimmed = False
    selected = sentences
    if len(selected) > _MAX_SENTENCES:
        if _is_question(selected[-1]):
            selected = [*selected[: _MAX_SENTENCES - 1], selected[-1]]
        else:
            selected = selected[:_MAX_SENTENCES]
        trimmed = True
    while len(selected) > 1 and sum(len(part.split()) for part in selected) > _MAX_WORDS:
        selected = selected[:-2] + selected[-1:] if _is_question(selected[-1]) else selected[:-1]
        trimmed = True
    if sum(len(part.split()) for part in selected) > _MAX_WORDS:
        words = selected[0].split()[:_MAX_WORDS]
        question = _is_question(selected[0])
        selected = [" ".join(words) + ("?" if question else "")]
        trimmed = True
    return " ".join(selected).strip(), trimmed


def _final_punctuation(text: str) -> str:
    result = text.replace("—", ", ").replace(";", ".")
    result = re.sub(r"\s+([.,;?!])", r"\1", result)
    return re.sub(r"\s+", " ", result).strip()


class SpeechFormatter:
    """Apply the D17 voice-style pipeline to every reply before synthesis."""

    def __init__(self, clock: Clock | None = None) -> None:
        self._clock = clock

    def format(self, text: str, *, exempt: bool = False) -> FormattedSpeech:
        violations: set[str] = set()
        stripped, had_markdown = _strip_markdown(text)
        if had_markdown:
            violations.add("markdown")
        converted, had_list = _convert_lists(stripped)
        if had_list:
            violations.add("list")
        expanded = expand_abbreviations(converted)
        today = self._clock.now().date() if self._clock is not None else None
        verbalized = verbalize_for_speech(expanded, today)
        sentences = _split_sentences(verbalized)
        if exempt:
            formatted = " ".join(sentences)
        else:
            limited: list[str] = []
            for sentence in sentences:
                new_sentence, was_limited = _limit_time_options(sentence)
                if was_limited:
                    violations.add("too_many_options")
                limited.append(new_sentence)
            formatted, was_trimmed = _trim_sentences(limited)
            if was_trimmed:
                violations.add("too_long")
        ordered = tuple(sorted(violations & _FORMATTED_VIOLATIONS))
        return FormattedSpeech(text=_final_punctuation(formatted), violations=ordered)


def split_sentences(text: str, *, min_chars: int = 12, max_chars: int = 220) -> list[str]:
    """Convenience wrapper used by the graph streaming node."""
    segmenter = SentenceSegmenter(min_chars=min_chars, max_chars=max_chars)
    emitted = segmenter.push(text)
    emitted.extend(segmenter.flush())
    return emitted
