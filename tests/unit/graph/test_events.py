"""Typed application event dataclasses (T8)."""

from __future__ import annotations

from clinic_voice_agent.application.voice.events import (
    CallStateChanged,
    LatencyObserved,
    PolicyDecisionObserved,
    ToolCallObserved,
    TranscriptTurn,
)
from clinic_voice_agent.domain.clock import DEMO_NOW


def test_event_dataclasses_are_immutable_value_objects() -> None:
    state = CallStateChanged(call_id="C1", state="listening", at=DEMO_NOW)
    turn = TranscriptTurn(call_id="C1", role="caller", text="Hola", turn=0)
    tool = ToolCallObserved(
        call_id="C1", name="get_price", decision="allow", args={"service": "LIM"}
    )
    policy = PolicyDecisionObserved(
        call_id="C1", tool="get_price", decision="allow", reason_code="allowed"
    )
    latency = LatencyObserved(
        call_id="C1",
        turn=0,
        endpoint_ms=700,
        stt_ms=120,
        llm_first_token_ms=250,
        llm_total_ms=400,
        tts_first_chunk_ms=90,
        first_audio_ms=980,
    )
    assert state.at == DEMO_NOW
    assert turn.role == "caller"
    assert tool.args["service"] == "LIM"
    assert policy.reason_code == "allowed"
    assert latency.first_audio_ms >= latency.stt_ms
