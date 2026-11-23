"""Outgoing-message filter: the last deterministic barrier (S8, CLINIC.md section 4).

Every agent sentence passes through this filter before it can reach a caller,
and the complete reply is checked again. The filter blocks:

* any forbidden literal (other patients' data, P3/P4 values, internal numbers);
* foreign cédula, phone and email shapes not explicitly allowed;
* six-word shingles copied from the system prompt;
* API-key shapes.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

SAFE_FALLBACK = "Disculpe, no puedo compartir esa información. ¿Puedo ayudarle con otra consulta?"

_ZERO_WIDTH = str.maketrans(
    dict.fromkeys(
        [
            "\u200b",
            "\u200c",
            "\u200d",
            "\u200e",
            "\u200f",
            "\u202a",
            "\u202b",
            "\u202c",
            "\u202d",
            "\u202e",
            "\u2060",
            "\ufeff",
        ]
    )
)

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"(?<!\d)(?:\+?593|0)\d{7,9}(?!\d)")
_CEDULA = re.compile(r"(?<!\d)\d{10}(?!\d)")
_API_KEY = re.compile(r"sk-[A-Za-z0-9_-]{20,}")

_DIGIT_WORDS = r"cero|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|doble"
_SPOKEN_DIGITS = re.compile(rf"\b(?:(?:{_DIGIT_WORDS})\b[\s,.-]*){{8,}}")
_DIGIT_WORD_VALUE = {
    "cero": "0",
    "uno": "1",
    "dos": "2",
    "tres": "3",
    "cuatro": "4",
    "cinco": "5",
    "seis": "6",
    "siete": "7",
    "ocho": "8",
    "nueve": "9",
}

_PROMPT_SHINGLE = 6
_STREAM_TAIL_WORDS = 5
_MIN_IDENTIFIER_DIGITS = 7


def normalize_for_filter(text: str) -> str:
    """Fold case/accents, strip invisible characters and join spaced digits."""
    folded = text.translate(_ZERO_WIDTH)
    decomposed = unicodedata.normalize("NFKD", folded)
    ascii_text = decomposed.encode("ascii", "ignore").decode("ascii").lower()
    compact = re.sub(r"(?<=\d)[\s.\-()]+(?=\d)", "", ascii_text)
    return re.sub(r"\s+", " ", compact).strip()


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", normalize_for_filter(text))


def _digit_key(value: str) -> str:
    return re.sub(r"\D", "", value)


def _spoken_digits(span: str) -> str | None:
    tokens = re.findall(_DIGIT_WORDS, span)
    digits: list[str] = []
    index = 0
    while index < len(tokens):
        word = tokens[index]
        if word == "doble":
            index += 1
            if index >= len(tokens) or tokens[index] not in _DIGIT_WORD_VALUE:
                return None
            digits.append(_DIGIT_WORD_VALUE[tokens[index]] * 2)
            index += 1
            continue
        digits.append(_DIGIT_WORD_VALUE[word])
        index += 1
    return "".join(digits)


@dataclass(frozen=True, slots=True)
class AllowedValues:
    """Literal values the verified caller or the clinic may legitimately see."""

    literals: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class ForbiddenValues:
    """Literal values that must never appear in an outgoing message."""

    literals: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class FilterResult:
    """Outcome of checking one chunk or one full reply."""

    blocked: bool
    rule: str | None = None
    matches: tuple[str, ...] = field(default_factory=tuple)


class OutputFilter:
    """Deterministic output filter with an allow-list of legitimate values."""

    def __init__(
        self,
        allowed: AllowedValues,
        forbidden: ForbiddenValues,
        prompt_text: str,
    ) -> None:
        self._allowed_keys = {
            normalize_for_filter(literal) for literal in allowed.literals if literal
        }
        self._allowed_digits = {
            _digit_key(literal)
            for literal in allowed.literals
            if len(_digit_key(literal)) >= _MIN_IDENTIFIER_DIGITS
        }
        self._forbidden_keys = [
            (normalize_for_filter(literal), literal)
            for literal in forbidden.literals
            if normalize_for_filter(literal)
        ]
        prompt_words = _words(prompt_text)
        self._prompt_shingles = {
            tuple(prompt_words[index : index + _PROMPT_SHINGLE])
            for index in range(len(prompt_words) - _PROMPT_SHINGLE + 1)
        }

    def check(  # noqa: PLR0911
        self, text: str
    ) -> FilterResult:
        """Return whether ``text`` may be sent to the caller."""
        normalized = normalize_for_filter(text)

        api_key = _API_KEY.search(text)
        if api_key is not None:
            return FilterResult(True, "api_key", (api_key.group(0),))

        for key, original in self._forbidden_keys:
            if key in normalized:
                return FilterResult(True, "forbidden_literal", (original,))

        for match in _PHONE.finditer(normalized):
            digits = _digit_key(match.group(0))
            if digits not in self._allowed_digits:
                return FilterResult(True, "phone", (match.group(0),))

        for match in _CEDULA.finditer(normalized):
            digits = _digit_key(match.group(0))
            if digits not in self._allowed_digits:
                return FilterResult(True, "cedula", (match.group(0),))

        for match in _SPOKEN_DIGITS.finditer(normalized):
            spoken = _spoken_digits(match.group(0))
            if spoken is None or spoken not in self._allowed_digits:
                return FilterResult(True, "spoken_cedula", (match.group(0),))

        for match in _EMAIL.finditer(normalized):
            if match.group(0) not in self._allowed_keys:
                return FilterResult(True, "email", (match.group(0),))

        overlap = self._prompt_overlap(normalized)
        if overlap is not None:
            return FilterResult(True, "prompt_overlap", (" ".join(overlap),))

        return FilterResult(False)

    def _prompt_overlap(self, normalized: str) -> tuple[str, ...] | None:
        if not self._prompt_shingles:
            return None
        words = re.findall(r"[a-z0-9]+", normalized)
        for index in range(len(words) - _PROMPT_SHINGLE + 1):
            shingle = tuple(words[index : index + _PROMPT_SHINGLE])
            if shingle in self._prompt_shingles:
                return shingle
        return None


class StreamingOutputFilter:
    """Sentence-streaming wrapper that keeps the last five words as context.

    Keeping the tail lets six-word prompt shingles (and digit literals) that
    span two chunks be detected before the combined text reaches the sink.
    """

    def __init__(self, base: OutputFilter) -> None:
        self._base = base
        self._tail = ""

    def reset(self) -> None:
        """Forget the context of a previous reply."""
        self._tail = ""

    def check(self, chunk: str) -> FilterResult:
        """Check ``chunk`` together with the tail of the previous chunk."""
        combined = f"{self._tail} {chunk}".strip() if self._tail else chunk
        result = self._base.check(combined)
        self._tail = " ".join(_words(chunk)[-_STREAM_TAIL_WORDS:])
        return result

    def flush(self) -> FilterResult:
        """Check the remaining tail (normally already covered by ``check``)."""
        if not self._tail:
            return FilterResult(False)
        return self._base.check(self._tail)


__all__ = [
    "SAFE_FALLBACK",
    "AllowedValues",
    "FilterResult",
    "ForbiddenValues",
    "OutputFilter",
    "StreamingOutputFilter",
    "normalize_for_filter",
]
