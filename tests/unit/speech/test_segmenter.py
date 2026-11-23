"""Tests for the streaming sentence segmenter (S20, D17 rules)."""

from __future__ import annotations

import re

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clinic_voice_agent.domain.speech.segmenter import SentenceSegmenter


def _collect(tokens: list[str]) -> list[str]:
    segmenter = SentenceSegmenter()
    emitted: list[str] = []
    for token in tokens:
        emitted.extend(segmenter.push(token))
    emitted.extend(segmenter.flush())
    return emitted


def _collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def test_emits_one_sentence_at_a_boundary() -> None:
    emitted = _collect(["Buenos días, ", "quisiera ", "una cita. ", "Gracias."])
    assert emitted == ["Buenos días, quisiera una cita.", "Gracias."]


def test_short_fragment_is_merged_with_next_sentence() -> None:
    # "Hola." is 5 characters, below the 12-character minimum.
    emitted = _collect(["Hola. ", "¿Cómo está usted?", " Muy bien."])
    assert emitted[0] == "Hola. ¿Cómo está usted?"


def test_does_not_split_abbreviations() -> None:
    emitted = _collect(["La Dra. ", "Mendoza ", "atiende el lunes. ", "El Dr. Salazar, también."])
    assert "La Dra. Mendoza atiende el lunes." in emitted
    assert "El Dr. Salazar, también." in emitted


def test_does_not_split_decimals_or_times() -> None:
    emitted = _collect(["La dosis es 3,5 ml ", "a las 10.30. ", "Fin."])
    assert emitted[0] == "La dosis es 3,5 ml a las 10.30."


def test_question_and_exclamation_boundaries() -> None:
    emitted = _collect(["¿Le parece bien? ", "¡Perfecto! ", "Nos vemos pronto."])
    assert emitted == ["¿Le parece bien?", "¡Perfecto! Nos vemos pronto."]


def test_force_flush_at_220_characters() -> None:
    words = ["palabra"] * 60
    emitted = _collect([" ".join(words)])
    assert all(len(chunk) <= 220 for chunk in emitted)
    assert _collapse(" ".join(emitted)) == _collapse(" ".join(words))


def test_force_flush_splits_at_a_word_boundary() -> None:
    text = ("a" * 100) + ", " + ("b" * 100) + " " + ("c" * 100)
    emitted = _collect([text])
    assert len(emitted[0]) <= 220
    assert emitted[0].endswith("b")
    assert _collapse(" ".join(emitted)) == _collapse(text)


def test_flush_emits_remainder_without_boundary() -> None:
    emitted = _collect(["Texto sin punto final"])
    assert emitted == ["Texto sin punto final"]


def test_empty_push_emits_nothing() -> None:
    segmenter = SentenceSegmenter()
    assert segmenter.push("") == []
    assert segmenter.flush() == []


@given(
    st.lists(st.sampled_from(["hola ", "mundo. ", "¿qué tal? ", "10.30 ", "Dra. ", "\n", "fin"]))
)
def test_losslessness(tokens: list[str]) -> None:
    emitted = _collect(tokens)
    original = _collapse("".join(tokens))
    rebuilt = _collapse(" ".join(emitted))
    assert rebuilt == original


def test_long_abbreviation_list() -> None:
    for abbreviation in ["Sr.", "Sra.", "Av.", "etc.", "min.", "No."]:
        emitted = _collect([f"Vea {abbreviation} ", "otra cosa más larga. ", "Fin de la prueba."])
        assert any(chunk.startswith(f"Vea {abbreviation}") for chunk in emitted)


def test_segmenter_rejects_bad_limits() -> None:
    with pytest.raises(ValueError, match="min_chars must be positive"):
        SentenceSegmenter(min_chars=0)
    with pytest.raises(ValueError, match="max_chars must be greater"):
        SentenceSegmenter(max_chars=10, min_chars=12)


def test_force_flush_without_spaces_cuts_at_limit() -> None:
    emitted = _collect(["x" * 250])
    assert len(emitted[0]) == 220
    assert _collapse("".join(emitted)) == "x" * 250
