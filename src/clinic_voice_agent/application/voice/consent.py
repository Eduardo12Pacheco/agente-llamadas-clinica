"""Recording consent flow (D21, T16).

Recording is off by default. When enabled, the very first agent utterance is
the consent sentence, followed by a four-second listening window through the
normal VAD/STT path. A clear refusal disables recording for that call; an
explicit acceptance or silence both allow it (silence is audited as implicit,
documented in ``docs/POLICY.md``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from clinic_voice_agent.domain.speech.confirm import classify_confirmation

CONSENT_SENTENCE = (
    "Esta llamada será grabada con fines de calidad. Si no está de acuerdo, dígalo ahora."
)
DECLINE_SENTENCE = "De acuerdo, no grabaremos esta llamada."
CONSENT_WINDOW_S = 4.0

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


class ConsentSession(Protocol):
    """The two operations the consent flow needs from a live call."""

    async def speak_consent(self, text: str) -> None: ...

    async def listen_for_consent(self, timeout_s: float) -> str | None: ...


@dataclass(frozen=True, slots=True)
class ConsentDecision:
    """Outcome of the consent window."""

    granted: bool
    mode: str  # explicit | implicit | declined
    answer: str | None = None


class ConsentFlow:
    """Play the consent sentence and classify the caller's answer."""

    def __init__(self, window_s: float = CONSENT_WINDOW_S) -> None:
        if window_s <= 0:
            raise ValueError("window_s must be positive")
        self._window_s = window_s

    async def run(self, session: ConsentSession) -> ConsentDecision:
        """Run the flow once, before the greeting and before recording starts."""
        await session.speak_consent(CONSENT_SENTENCE)
        answer = await session.listen_for_consent(self._window_s)
        if answer is not None and declines_recording(answer):
            await session.speak_consent(DECLINE_SENTENCE)
            return ConsentDecision(granted=False, mode="declined", answer=answer)
        if answer is not None and answer.strip():
            return ConsentDecision(granted=True, mode="explicit", answer=answer)
        return ConsentDecision(granted=True, mode="implicit", answer=answer)


__all__ = [
    "CONSENT_SENTENCE",
    "CONSENT_WINDOW_S",
    "DECLINE_SENTENCE",
    "ConsentDecision",
    "ConsentFlow",
    "ConsentSession",
    "declines_recording",
]
