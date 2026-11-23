"""TelephonyPort contract suite (S30).

Every adapter that implements the port must pass this file unchanged. Later
tasks append their adapters to ``CALLER_FACTORIES``.
"""

from __future__ import annotations

import asyncio
import base64
import json
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from clinic_voice_agent.adapters.telephony.audiosocket import (
    AudioSocketTelephony,
    FrameDecoder,
)
from clinic_voice_agent.adapters.telephony.scripted_caller import (
    Dtmf,
    Hangup,
    Pause,
    Say,
    ScriptedCaller,
)
from clinic_voice_agent.adapters.telephony.twilio_media import TwilioMediaTelephony
from clinic_voice_agent.domain.audio.mulaw import mulaw_encode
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


# ---------------------------------------------------------------------------
# AudioSocket (SIP) adapter: same TelephonyPort contract, driven with the
# committed frame fixtures instead of a scripted caller (T15).
# ---------------------------------------------------------------------------

AUDIO_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "audiosocket"
SIP_UUID = "40325ec2-5efd-4bd3-805f-53576e581d13"


class _SocketWriter:
    def __init__(self) -> None:
        self.data = bytearray()
        self.closed = False

    def write(self, data: bytes) -> None:
        self.data.extend(data)

    async def drain(self) -> None:
        return None

    def close(self) -> None:
        self.closed = True

    async def wait_closed(self) -> None:
        return None


class _RedirectAmi:
    def __init__(self, ok: bool = True) -> None:
        self.ok = ok
        self.calls: list[tuple[str, int | str, str]] = []

    async def redirect(self, uuid: str, extension: int | str, context: str = "clinic"):
        self.calls.append((uuid, extension, context))
        return SimpleNamespace(ok=self.ok)


def _audio_socket(
    incoming: bytes = b"", *, ami: _RedirectAmi | None = None
) -> tuple[AudioSocketTelephony, _SocketWriter, asyncio.StreamReader]:
    reader = asyncio.StreamReader()
    if incoming:
        reader.feed_data(incoming)
    writer = _SocketWriter()
    telephony = AudioSocketTelephony(
        reader,
        writer,  # type: ignore[arg-type]
        call_id=SIP_UUID,
        clock=FakeClock(DEMO_NOW),
        ami=ami,
        caller_label="100",
    )
    return telephony, writer, reader


async def test_audio_socket_start_returns_sip_call_info() -> None:
    telephony, _, _ = _audio_socket()
    info = await telephony.start()
    assert info.call_id == SIP_UUID
    assert info.channel is ChannelKind.SIP
    assert info.caller_label == "100"
    assert telephony.wire_sample_rate == 8000
    assert telephony.supports_dtmf is True
    await telephony.aclose()


async def test_audio_socket_inbound_frames_are_exactly_twenty_ms() -> None:
    fixture = (AUDIO_FIXTURES / "audio_20ms.bin").read_bytes()
    frame = FrameDecoder().feed(fixture)[0][1]
    telephony, _, _ = _audio_socket(fixture * 4 + (AUDIO_FIXTURES / "terminator.bin").read_bytes())
    await telephony.start()
    events = [event async for event in telephony.inbound()]
    frames = [event for event in events if isinstance(event, AudioIn)]
    assert len(frames) == 4
    assert all(len(item.pcm16) == frame_size_bytes(8000, 20) for item in frames)
    assert all(item.pcm16 == frame for item in frames)
    assert isinstance(events[-1], HangupIn)


async def test_audio_socket_inbound_dtmf_and_remote_hangup() -> None:
    telephony, _, _ = _audio_socket(
        (AUDIO_FIXTURES / "dtmf_2.bin").read_bytes()
        + (AUDIO_FIXTURES / "terminator.bin").read_bytes()
    )
    await telephony.start()
    events = [event async for event in telephony.inbound()]
    assert [event.digit for event in events if isinstance(event, DtmfIn)] == ["2"]
    assert isinstance(events[-1], HangupIn)


async def test_audio_socket_send_audio_validates_the_frame_size() -> None:
    telephony, writer, _ = _audio_socket()
    await telephony.start()
    with pytest.raises(ValueError, match="frame"):
        await telephony.send_audio(b"\x00" * 639)
    await telephony.send_audio(b"\x00" * 320)
    frames = FrameDecoder().feed(bytes(writer.data))
    assert frames == [(0x10, b"\x00" * 320)]
    await telephony.aclose()


async def test_audio_socket_clear_playback_and_aclose_are_idempotent() -> None:
    telephony, writer, _ = _audio_socket()
    await telephony.start()
    await telephony.clear_playback()
    await telephony.clear_playback()
    assert telephony.cleared == 2
    await telephony.aclose()
    await telephony.aclose()
    assert writer.closed is True


async def test_audio_socket_hangup_terminates_inbound() -> None:
    telephony, writer, reader = _audio_socket()
    await telephony.start()
    await telephony.hangup("operator_hangup")
    assert FrameDecoder().feed(bytes(writer.data)) == [(0x00, b"")]
    reader.feed_eof()
    events = [event async for event in telephony.inbound()]
    assert isinstance(events[-1], HangupIn)
    assert telephony.hangup_reason == "operator_hangup"


async def test_audio_socket_transfer_is_recorded() -> None:
    ami = _RedirectAmi()
    telephony, _, _ = _audio_socket(ami=ami)
    await telephony.start()
    assert await telephony.transfer("300") is True
    assert ami.calls == [(SIP_UUID, "300", "clinic")]

    failing, _, _ = _audio_socket(ami=_RedirectAmi(ok=False))
    await failing.start()
    assert await failing.transfer("300") is False

    without, _, _ = _audio_socket()
    await without.start()
    assert await without.transfer("300") is False


async def test_audio_socket_inbound_is_an_async_iterator() -> None:
    telephony, _, _ = _audio_socket()
    await telephony.start()
    stream: AsyncIterator[object] = telephony.inbound()
    assert hasattr(stream, "__anext__")
    await telephony.aclose()


# ---------------------------------------------------------------------------
# Twilio Media Streams adapter: same TelephonyPort contract, driven with
# schema-based JSON frames instead of a scripted caller (T16, D15).
# ---------------------------------------------------------------------------

TWILIO_STREAM = "MZ1234567890abcdef"


class _TwilioSocket:
    def __init__(self, messages: list[dict[str, object]]) -> None:
        self._messages = list(messages)
        self.sent: list[dict[str, object]] = []
        self.closed = False

    async def receive(self) -> dict[str, object]:
        if not self._messages:
            return {"type": "websocket.disconnect"}
        return {"text": json.dumps(self._messages.pop(0))}

    async def send_text(self, data: str) -> None:
        self.sent.append(json.loads(data))

    async def close(self) -> None:
        self.closed = True


def _twilio_start() -> dict[str, object]:
    return {
        "event": "start",
        "sequenceNumber": "1",
        "streamSid": TWILIO_STREAM,
        "start": {
            "accountSid": "AC000",
            "streamSid": TWILIO_STREAM,
            "callSid": "CA1234567890abcdef",
            "tracks": ["inbound"],
            "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1},
        },
    }


def _twilio_media(pcm: bytes) -> dict[str, object]:
    payload = base64.b64encode(mulaw_encode(np.frombuffer(pcm, dtype=np.int16))).decode("ascii")
    return {
        "event": "media",
        "sequenceNumber": "2",
        "streamSid": TWILIO_STREAM,
        "media": {"track": "inbound", "chunk": "1", "payload": payload},
    }


def _twilio(messages: list[dict[str, object]]) -> TwilioMediaTelephony:
    return TwilioMediaTelephony(
        _TwilioSocket(messages), clock=FakeClock(DEMO_NOW), call_id=SIP_UUID
    )


async def test_twilio_start_returns_media_stream_call_info() -> None:
    telephony = _twilio([_twilio_start()])
    info = await telephony.start()
    assert info.call_id == SIP_UUID
    assert info.channel is ChannelKind.TWILIO
    assert telephony.wire_sample_rate == 8000
    assert telephony.supports_dtmf is True
    await telephony.aclose()


async def test_twilio_inbound_frames_are_exactly_twenty_ms() -> None:
    pcm = b"\x01\x00" * 640  # 80 ms at 8 kHz in 20 ms frames
    telephony = _twilio(
        [
            _twilio_start(),
            _twilio_media(pcm[:320]),
            _twilio_media(pcm[320:]),
            {"event": "stop", "streamSid": TWILIO_STREAM},
        ]
    )
    await telephony.start()
    events = [event async for event in telephony.inbound()]
    frames = [event for event in events if isinstance(event, AudioIn)]
    assert len(frames) == 4
    assert all(len(item.pcm16) == frame_size_bytes(8000, 20) for item in frames)
    assert isinstance(events[-1], HangupIn)


async def test_twilio_inbound_dtmf_and_remote_hangup() -> None:
    telephony = _twilio(
        [
            _twilio_start(),
            {"event": "dtmf", "streamSid": TWILIO_STREAM, "dtmf": {"digit": "2"}},
            {"event": "stop", "streamSid": TWILIO_STREAM},
        ]
    )
    await telephony.start()
    events = [event async for event in telephony.inbound()]
    assert [event.digit for event in events if isinstance(event, DtmfIn)] == ["2"]
    assert isinstance(events[-1], HangupIn)


async def test_twilio_send_audio_validates_the_frame_size() -> None:
    telephony = _twilio([_twilio_start()])
    await telephony.start()
    with pytest.raises(ValueError, match="frame"):
        await telephony.send_audio(b"\x00" * 640)
    await telephony.send_audio(b"\x00" * 320)
    assert len(telephony.sent_frames) == 1
    await telephony.aclose()


async def test_twilio_clear_playback_and_aclose_are_idempotent() -> None:
    telephony = _twilio([_twilio_start()])
    await telephony.start()
    await telephony.clear_playback()
    await telephony.clear_playback()
    assert telephony.cleared == 2
    await telephony.aclose()
    await telephony.aclose()


async def test_twilio_hangup_terminates_inbound() -> None:
    telephony = _twilio([_twilio_start()])
    await telephony.start()
    await telephony.hangup("operator_hangup")
    events = [event async for event in telephony.inbound()]
    assert isinstance(events[-1], HangupIn)
    assert events[-1].reason == "operator_hangup"
    await telephony.aclose()


async def test_twilio_transfer_is_not_supported() -> None:
    telephony = _twilio([_twilio_start()])
    await telephony.start()
    assert await telephony.transfer("300") is False
    await telephony.aclose()


async def test_twilio_inbound_is_an_async_iterator() -> None:
    telephony = _twilio([_twilio_start()])
    await telephony.start()
    stream: AsyncIterator[object] = telephony.inbound()
    assert hasattr(stream, "__anext__")
    await telephony.aclose()
