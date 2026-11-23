"""Recording consent sentence and decline detection (D21, T13)."""

from __future__ import annotations

from clinic_voice_agent.application.voice.consent import (
    CONSENT_SENTENCE,
    DECLINE_SENTENCE,
    declines_recording,
)


def test_consent_sentence_matches_d21() -> None:
    assert CONSENT_SENTENCE.startswith("Esta llamada será grabada con fines de calidad.")
    assert "dígalo ahora" in CONSENT_SENTENCE


def test_declines_recording_accepts_documented_forms() -> None:
    for text in ("no", "No, no autorizo.", "no quiero", "no estoy de acuerdo", "NO GRACIAS"):
        assert declines_recording(text) is True


def test_declines_recording_rejects_acceptance() -> None:
    for text in ("sí", "de acuerdo", "adelante", "por supuesto"):
        assert declines_recording(text) is False
    assert "no grabaremos" in DECLINE_SENTENCE
