"""ASR text normalisation and hallucination filtering (S18, D7)."""

from __future__ import annotations

import re
import unicodedata

from clinic_voice_agent.domain.speech.digits import spoken_to_digits
from clinic_voice_agent.domain.speech.numbers import words_to_number

_WHITESPACE = re.compile(r"\s+")
_NON_WORD = re.compile(r"[^\w\s]")
_DIGITS_ONLY = re.compile(r"^\d+$")
_MIN_LETTERS = 2
_MIN_DIGIT_LETTERS = 6
_NO_SPEECH_THRESHOLD = 0.6
_AVG_LOGPROB_THRESHOLD = -1.0

_HALLUCINATIONS = frozenset(
    {
        "subtitulos realizados por la comunidad de amara org",
        "gracias por ver el video",
        "gracias por ver",
        "suscribete",
        "musica",
        "aplausos",
    }
)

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
_DIGIT_WORDS = frozenset(_DIGIT_VALUES)
_TEEN_WORDS = {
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
_TENS_WORDS = {
    "treinta": 30,
    "cuarenta": 40,
    "cincuenta": 50,
    "sesenta": 60,
    "setenta": 70,
    "ochenta": 80,
    "noventa": 90,
}
_COMPOUND_WORDS = frozenset(
    {
        "cien",
        "ciento",
        "doscientos",
        "doscientas",
        "trescientos",
        "trescientas",
        "cuatrocientos",
        "cuatrocientas",
        "quinientos",
        "quinientas",
        "seiscientos",
        "seiscientas",
        "setecientos",
        "setecientas",
        "ochocientos",
        "ochocientas",
        "novecientos",
        "novecientas",
        "mil",
    }
)


def normalize_text(text: str) -> str:
    """NFKC-normalize and collapse whitespace."""
    return _WHITESPACE.sub(" ", unicodedata.normalize("NFKC", text)).strip()


def fold_accents(text: str) -> str:
    """Remove combining accents while preserving case."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _canonical(text: str) -> str:
    folded = fold_accents(normalize_text(text)).lower()
    return _WHITESPACE.sub(" ", _NON_WORD.sub(" ", folded)).strip()


def is_hallucination(
    text: str,
    *,
    no_speech_prob: float | None = None,
    avg_logprob: float | None = None,
) -> bool:
    """Detect empty, blocklisted or low-confidence Whisper output (D7)."""
    canonical = _canonical(text)
    # A pure digit string is a cédula/phone read-back, not Whisper noise.
    if _DIGITS_ONLY.match(canonical) and len(canonical) >= _MIN_DIGIT_LETTERS:
        return False
    if sum(char.isalpha() for char in canonical) < _MIN_LETTERS:
        return True
    if canonical in _HALLUCINATIONS:
        return True
    return (
        no_speech_prob is not None
        and avg_logprob is not None
        and no_speech_prob > _NO_SPEECH_THRESHOLD
        and avg_logprob < _AVG_LOGPROB_THRESHOLD
    )


def _canonicalize_tokens(tokens: list[str]) -> list[str]:
    result: list[str] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if _DIGITS_ONLY.match(token):
            result.append(token)
            index += 1
        elif token in _DIGIT_WORDS:
            end = index
            while end < len(tokens) and tokens[end] in _DIGIT_WORDS:
                end += 1
            result.append(spoken_to_digits(" ".join(tokens[index:end])))
            index = end
        elif token in _TEEN_WORDS:
            end = index + 1
            while end < len(tokens) and tokens[end] in _DIGIT_WORDS:
                end += 1
            suffix = spoken_to_digits(" ".join(tokens[index + 1 : end]))
            result.append(f"{_TEEN_WORDS[token]}{suffix}")
            index = end
        elif token in _TENS_WORDS:
            value = _TENS_WORDS[token]
            if (
                index + 2 < len(tokens)
                and tokens[index + 1] == "y"
                and tokens[index + 2] in (_DIGIT_WORDS)
            ):
                digit = _DIGIT_VALUES[tokens[index + 2]]
                result.append(str(value + digit))
                index += 3
            else:
                result.append(str(value))
                index += 1
        elif token in _COMPOUND_WORDS:
            end = index
            while end < len(tokens) and (
                tokens[end] in _COMPOUND_WORDS
                or tokens[end] in _TENS_WORDS
                or tokens[end] in _TEEN_WORDS
                or tokens[end] in _DIGIT_WORDS
                or tokens[end] == "y"
            ):
                end += 1
            compound = words_to_number(" ".join(tokens[index:end]))
            result.append(str(compound) if compound is not None else " ".join(tokens[index:end]))
            index = end
        else:
            result.append(token)
            index += 1
    return result


def normalize_for_wer(text: str) -> str:
    """Normalise reference/hypothesis text before WER (D34)."""
    canonical = _canonical(text)
    if not canonical:
        return ""
    return " ".join(_canonicalize_tokens(canonical.split()))
