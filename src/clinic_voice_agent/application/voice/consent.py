"""Recording consent sentence and decline detection (D21, T13/T16).

Recording is off by default: the session only calls this module when
``settings.recording_enabled`` is true. T16 wires the recorder itself; the
sentence and the deterministic decline check live here so both the session and
the consent flow share them.
"""

from __future__ import annotations

from clinic_voice_agent.domain.speech.confirm import classify_confirmation

CONSENT_SENTENCE = (
    "Esta llamada será grabada con fines de calidad. Si no está de acuerdo, dígalo ahora."
)
DECLINE_SENTENCE = "De acuerdo, no grabaremos esta llamada."

_DECLINE_PHRASES = (
    "no autorizo",
    "no quiero",
    "no estoy de acuerdo",
    "no acepto",
    "no gracias",
)


def declines_recording(text: str) -> bool:
    """True when the caller clearly refuses the recording."""
    lowered = text.strip().lower()
    if any(phrase in lowered for phrase in _DECLINE_PHRASES):
        return True
    return classify_confirmation(text) == "no"


__all__ = ["CONSENT_SENTENCE", "DECLINE_SENTENCE", "declines_recording"]
