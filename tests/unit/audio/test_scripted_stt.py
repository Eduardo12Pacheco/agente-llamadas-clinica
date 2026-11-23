"""Deterministic scripted STT for tests and CI (S25 fake, T11)."""

from __future__ import annotations

import pytest

from clinic_voice_agent.adapters.audio.scripted_stt import ScriptedStt, SttScriptExhausted
from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock
from clinic_voice_agent.domain.models import SttHints, Transcript


def test_returns_transcripts_in_order_with_metadata() -> None:
    stt = ScriptedStt(["hola", "quiero una cita"], elapsed_ms=120)
    first = stt.transcribe_sync(b"\x00\x00" * 16000)
    second = stt.transcribe_sync(b"\x00\x00" * 8000)
    assert first.text == "hola"
    assert first.elapsed_ms == 120
    assert first.duration_ms == 1000
    assert second.text == "quiero una cita"
    assert second.duration_ms == 500


def test_accepts_full_transcripts_and_keeps_them() -> None:
    transcript = Transcript(text="cita", avg_logprob=-0.2, no_speech_prob=0.1)
    stt = ScriptedStt([transcript])
    assert stt.transcribe_sync(b"") == transcript


def test_strict_mode_raises_when_the_script_is_exhausted() -> None:
    stt = ScriptedStt(["uno"])
    stt.transcribe_sync(b"")
    with pytest.raises(SttScriptExhausted):
        stt.transcribe_sync(b"")


def test_non_strict_mode_returns_an_empty_transcript() -> None:
    stt = ScriptedStt([], strict=False)
    assert stt.transcribe_sync(b"\x00\x00" * 1600).text == ""


def test_records_hints_and_calls() -> None:
    stt = ScriptedStt(["hola"])
    hints = SttHints(hotwords=("endodoncia",))
    stt.transcribe_sync(b"", hints=hints)
    assert stt.calls == 1
    assert stt.hints_seen == [hints]


def test_describe_and_warmup() -> None:
    stt = ScriptedStt(["hola"])
    assert stt.describe().provider == "scripted"
    stt.warmup_sync()
    assert stt.calls == 0


def test_clock_delay_is_awaited() -> None:
    clock = FakeClock(DEMO_NOW)
    stt = ScriptedStt(["hola"], elapsed_ms=250, clock=clock)
    transcript = stt.transcribe_sync(b"")
    assert transcript.elapsed_ms == 250
    assert clock.monotonic() == pytest.approx(0.25)
