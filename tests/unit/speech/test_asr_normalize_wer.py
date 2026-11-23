"""Tests for ASR text normalisation, hallucination filter and WER/CER (S18, D7)."""

from __future__ import annotations

import pytest

from clinic_voice_agent.domain.speech.asr_normalize import (
    fold_accents,
    is_hallucination,
    normalize_for_wer,
    normalize_text,
)
from clinic_voice_agent.domain.speech.wer import cer, word_error_rate


def test_normalize_text_nfkc_and_whitespace() -> None:
    assert normalize_text("  \uff28\uff4f\uff4c\uff41\t mundo \n clínica  ") == "Hola mundo clínica"


def test_fold_accents() -> None:
    assert fold_accents("Clínica Odontológica Peña") == "Clinica Odontologica Pena"


@pytest.mark.parametrize(
    "text",
    [
        "",
        " ",
        "a",
        "Subtítulos realizados por la comunidad de Amara.org",
        "¡Gracias por ver el video!",
    ],
)
def test_is_hallucination_blocklist(text: str) -> None:
    assert is_hallucination(text) is True


def test_is_hallucination_accepts_real_speech() -> None:
    assert is_hallucination("Quisiera agendar una cita") is False


def test_is_hallucination_accepts_a_cedula_read_back() -> None:
    assert is_hallucination("2801234564") is False
    assert is_hallucination("dos ocho cero uno dos tres cuatro cinco seis cuatro") is False
    assert is_hallucination("123") is True


def test_is_hallucination_low_confidence() -> None:
    assert is_hallucination("texto", no_speech_prob=0.7, avg_logprob=-1.2) is True
    assert is_hallucination("texto", no_speech_prob=0.5, avg_logprob=-1.2) is False
    assert is_hallucination("texto", no_speech_prob=0.7, avg_logprob=-0.5) is False


def test_normalize_for_wer() -> None:
    assert normalize_for_wer("¡Hola, MUNDO!") == "hola mundo"
    assert normalize_for_wer("dos ocho cero uno") == "2801"
    assert normalize_for_wer("treinta y uno") == "31"
    assert normalize_for_wer("15/03/1995") == "15 03 1995"
    assert normalize_for_wer("") == ""


def test_word_error_rate() -> None:
    assert word_error_rate("hola mundo", "hola mundo") == 0.0
    assert word_error_rate("hola mundo", "hola mudo") == pytest.approx(0.5)
    assert word_error_rate("hola mundo", "hola") == pytest.approx(0.5)
    assert word_error_rate("hola", "hola mundo") == pytest.approx(1.0)
    assert word_error_rate("", "") == 0.0
    assert word_error_rate("", "hola") == 1.0
    assert word_error_rate("hola", "") == 1.0


def test_cer() -> None:
    assert cer("abc", "abc") == 0.0
    assert cer("abc", "abd") == pytest.approx(1 / 3)
    assert cer("", "") == 0.0
    assert cer("", "a") == 1.0
    assert cer("a", "") == 1.0


def test_normalize_for_wer_teen_tens_and_compound_numbers() -> None:
    assert normalize_for_wer("veintiocho cero") == "280"
    assert normalize_for_wer("cuarenta") == "40"
    assert normalize_for_wer("mil novecientos noventa y cinco") == "1995"
