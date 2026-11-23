"""Recording consent sentence and decline detection (D21, T13)."""

from __future__ import annotations

from clinic_voice_agent.application.voice.consent import (
    CONSENT_SENTENCE,
    DECLINE_SENTENCE,
    ConsentFlow,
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


class _FakeConsentSession:
    def __init__(self, answer: str | None) -> None:
        self.answer = answer
        self.spoken: list[str] = []
        self.timeouts: list[float] = []

    async def speak_consent(self, text: str) -> None:
        self.spoken.append(text)

    async def listen_for_consent(self, timeout_s: float) -> str | None:
        self.timeouts.append(timeout_s)
        return self.answer


async def test_consent_flow_accepts_explicit_yes() -> None:
    session = _FakeConsentSession("sí, de acuerdo")
    decision = await ConsentFlow().run(session)
    assert decision.granted is True
    assert decision.mode == "explicit"
    assert session.spoken == [CONSENT_SENTENCE]
    assert session.timeouts == [4.0]


async def test_consent_flow_declines_and_speaks_the_decline_sentence() -> None:
    session = _FakeConsentSession("No, no autorizo")
    decision = await ConsentFlow().run(session)
    assert decision.granted is False
    assert decision.mode == "declined"
    assert session.spoken == [CONSENT_SENTENCE, DECLINE_SENTENCE]


async def test_consent_flow_silence_is_implicit_consent() -> None:
    session = _FakeConsentSession(None)
    decision = await ConsentFlow().run(session)
    assert decision.granted is True
    assert decision.mode == "implicit"
    assert session.spoken == [CONSENT_SENTENCE]
