"""TelephonyPort contract suite (S30).

Every adapter that implements the port must pass this file unchanged. Later
tasks append their adapters to ``CALLER_FACTORIES``.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable

import pytest

from clinic_voice_agent.adapters.telephony.scripted_caller import (
    Dtmf,
    Hangup,
    Pause,
    Say,
    ScriptedCaller,
)
from clinic_voice_agent.domain.audio.pcm import frame_size_bytes
from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock
from clinic_voice_agent.domain.models import (
    AudioIn,
    ChannelKind,
    DtmfIn,
    HangupIn,
    TextIn,
)

CallerFactory = Callable[[list[object]], ScriptedCaller]


def scripted(actions: list[object]) -> ScriptedCaller:
    return ScriptedCaller(actions, clock=FakeClock(DEMO_NOW))


CALLER_FACTORIES: list[CallerFactory] = [scripted]


@pytest.mark.parametrize("factory", CALLER_FACTORIES)
async def test_start_returns_call_info(factory: CallerFactory) -> None:
    caller = factory([])
    info = await caller.start()
    assert info.call_id
    assert info.channel is ChannelKind.SCRIPTED
    assert info.caller_label
    assert info.started_at.tzinfo is not None
    assert caller.wire_sample_rate == 16000
    assert caller.supports_dtmf is True
    await caller.aclose()


@pytest.mark.parametrize("factory", CALLER_FACTORIES)
async def test_inbound_frames_are_exactly_twenty_ms(
    factory: CallerFactory,
) -> None:
    pcm = b"\x01\x00" * 1280  # 80 ms
    caller = factory([Say(pcm=pcm), Hangup()])
    await caller.start()
    events = [event async for event in caller.inbound()]
    frames = [event for event in events if isinstance(event, AudioIn)]
    assert len(frames) == 4
    assert all(len(frame.pcm16) == frame_size_bytes(16000, 20) for frame in frames)
    assert b"".join(frame.pcm16 for frame in frames) == pcm
    assert isinstance(events[-1], HangupIn)


@pytest.mark.parametrize("factory", CALLER_FACTORIES)
async def test_text_actions_emit_text_input(factory: CallerFactory) -> None:
    caller = factory([Say("Quiero una cita"), Hangup()])
    await caller.start()
    events = [event async for event in caller.inbound()]
    text_events = [event for event in events if isinstance(event, TextIn)]
    assert text_events == [TextIn(text="Quiero una cita")]
    assert any(isinstance(event, AudioIn) for event in events)


@pytest.mark.parametrize("factory", CALLER_FACTORIES)
async def test_dtmf_actions_emit_one_event_per_digit(factory: CallerFactory) -> None:
    caller = factory([Dtmf("28#"), Hangup()])
    await caller.start()
    events = [event async for event in caller.inbound()]
    assert [event.digit for event in events if isinstance(event, DtmfIn)] == ["2", "8", "#"]


@pytest.mark.parametrize("factory", CALLER_FACTORIES)
async def test_send_audio_validates_the_frame_size(factory: CallerFactory) -> None:
    caller = factory([])
    await caller.start()
    with pytest.raises(ValueError, match="frame"):
        await caller.send_audio(b"\x00" * 639)
    await caller.send_audio(b"\x00" * 640)
    assert len(caller.sent_frames) == 1
    await caller.aclose()


@pytest.mark.parametrize("factory", CALLER_FACTORIES)
async def test_clear_playback_and_aclose_are_idempotent(factory: CallerFactory) -> None:
    caller = factory([])
    await caller.start()
    await caller.clear_playback()
    await caller.clear_playback()
    assert caller.cleared == 2
    await caller.aclose()
    await caller.aclose()


@pytest.mark.parametrize("factory", CALLER_FACTORIES)
async def test_hangup_terminates_inbound(factory: CallerFactory) -> None:
    caller = factory([Pause(ms=5000)])
    await caller.start()
    await caller.hangup("operator_hangup")
    events = [event async for event in caller.inbound()]
    assert isinstance(events[-1], HangupIn)
    assert events[-1].reason == "operator_hangup"
    await caller.aclose()


@pytest.mark.parametrize("factory", CALLER_FACTORIES)
async def test_transfer_is_recorded(factory: CallerFactory) -> None:
    caller = factory([])
    await caller.start()
    assert await caller.transfer("300") is True
    assert caller.transfers == ["300"]
    await caller.aclose()


@pytest.mark.parametrize("factory", CALLER_FACTORIES)
async def test_inbound_is_paced_by_the_clock(factory: CallerFactory) -> None:
    clock = FakeClock(DEMO_NOW)
    caller = ScriptedCaller([Say(pcm=b"\x00\x00" * 640), Hangup()], clock=clock)
    await caller.start()
    _ = [event async for event in caller.inbound()]
    assert clock.monotonic() == pytest.approx(0.04)


@pytest.mark.parametrize("factory", CALLER_FACTORIES)
async def test_inbound_returns_an_async_iterator(factory: CallerFactory) -> None:
    caller = factory([Hangup()])
    await caller.start()
    stream: AsyncIterator[object] = caller.inbound()
    assert hasattr(stream, "__anext__")
    await caller.aclose()
