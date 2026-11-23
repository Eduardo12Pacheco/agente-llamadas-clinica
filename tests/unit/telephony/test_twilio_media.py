"""Twilio Media Streams adapter and signature validation (S34, D15, T16)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from clinic_voice_agent.adapters.telephony.twilio_media import (
    TwilioMediaTelephony,
    compute_signature,
    validate_signature,
)
from clinic_voice_agent.domain.audio.mulaw import mulaw_decode, mulaw_encode
from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock
from clinic_voice_agent.domain.models import AudioIn, ChannelKind, DtmfIn, HangupIn

STREAM_SID = "MZ1234567890abcdef"
CALL_SID = "CA1234567890abcdef"


class FakeTwilioSocket:
    """A Twilio WebSocket double: queued text frames and captured output."""

    def __init__(self, messages: list[dict[str, Any]] | None = None) -> None:
        self._messages: list[dict[str, Any]] = list(messages or [])
        self.sent: list[dict[str, Any]] = []
        self.closed = False

    async def receive(self) -> dict[str, Any]:
        if not self._messages:
            return {"type": "websocket.disconnect"}
        return {"text": json.dumps(self._messages.pop(0))}

    async def send_text(self, data: str) -> None:
        self.sent.append(json.loads(data))

    async def close(self) -> None:
        self.closed = True


def _event(event: str, **payload: Any) -> dict[str, Any]:
    return {"event": event, "streamSid": STREAM_SID, **payload}


def _start_payload() -> dict[str, Any]:
    return _event(
        "start",
        sequenceNumber="1",
        start={
            "accountSid": "AC000",
            "streamSid": STREAM_SID,
            "callSid": CALL_SID,
            "tracks": ["inbound"],
            "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1},
        },
        streamSid=STREAM_SID,
    )


def _media(pcm: bytes) -> dict[str, Any]:
    payload = base64.b64encode(mulaw_encode(np.frombuffer(pcm, dtype=np.int16))).decode("ascii")
    return _event(
        "media",
        sequenceNumber="2",
        media={"track": "inbound", "chunk": "1", "payload": payload},
    )


def _telephony(messages: list[dict[str, Any]]) -> tuple[TwilioMediaTelephony, FakeTwilioSocket]:
    socket = FakeTwilioSocket(messages)
    telephony = TwilioMediaTelephony(socket, clock=FakeClock(DEMO_NOW))
    return telephony, socket


async def test_start_parses_connected_and_start_frames() -> None:
    telephony, _socket = _telephony(
        [{"event": "connected", "protocol": "Call", "version": "1.0.0"}, _start_payload()]
    )
    info = await telephony.start()
    assert info.call_id == CALL_SID
    assert info.channel is ChannelKind.TWILIO
    assert info.caller_label == "twilio"
    assert telephony.wire_sample_rate == 8000
    assert telephony.supports_dtmf is True
    await telephony.aclose()


async def test_inbound_media_is_decoded_and_reassembled_into_20ms_frames() -> None:
    samples = (np.arange(480) * 64 - 12000).astype(np.int16)
    pcm = samples.tobytes()
    # Three chunks of 80 samples each: the adapter must emit whole 320-byte frames.
    chunks = [_media(pcm[index * 160 : (index + 1) * 160]) for index in range(3)]
    telephony, _socket = _telephony([_start_payload(), *chunks, _event("stop")])
    await telephony.start()
    events = [event async for event in telephony.inbound()]
    frames = [event for event in events if isinstance(event, AudioIn)]
    assert len(frames) == 1
    expected = b"".join(
        mulaw_decode(base64.b64decode(chunk["media"]["payload"])).tobytes() for chunk in chunks[:2]
    )
    assert frames[0].pcm16 == expected


async def test_inbound_dtmf_and_stop_events() -> None:
    telephony, _socket = _telephony(
        [
            _start_payload(),
            _event("dtmf", dtmf={"track": "inbound", "digit": "2"}),
            _event("stop", stop={"accountSid": "AC000", "callSid": CALL_SID}),
        ]
    )
    await telephony.start()
    events = [event async for event in telephony.inbound()]
    assert [event.digit for event in events if isinstance(event, DtmfIn)] == ["2"]
    assert isinstance(events[-1], HangupIn)


async def test_send_audio_encodes_mulaw_media_and_validates_frame_size() -> None:
    telephony, socket = _telephony([_start_payload()])
    await telephony.start()
    with pytest.raises(ValueError, match="frame"):
        await telephony.send_audio(b"\x00" * 640)
    frame = np.zeros(160, dtype=np.int16).tobytes()
    await telephony.send_audio(frame)
    assert len(socket.sent) == 1
    assert socket.sent[0]["event"] == "media"
    assert socket.sent[0]["streamSid"] == STREAM_SID
    payload = base64.b64decode(socket.sent[0]["media"]["payload"])
    assert len(payload) == 160
    await telephony.aclose()


async def test_mark_and_clear_messages_follow_the_documented_schema() -> None:
    telephony, socket = _telephony([_start_payload()])
    await telephony.start()
    await telephony.mark_sentence(3)
    await telephony.clear_playback()
    assert socket.sent[0] == {
        "event": "mark",
        "streamSid": STREAM_SID,
        "mark": {"name": "sentence-3"},
    }
    assert socket.sent[1] == {"event": "clear", "streamSid": STREAM_SID}
    await telephony.aclose()


async def test_transfer_is_not_supported_and_inbound_is_an_async_iterator() -> None:
    telephony, _socket = _telephony([_start_payload()])
    await telephony.start()
    assert await telephony.transfer("300") is False
    stream: AsyncIterator[object] = telephony.inbound()
    assert hasattr(stream, "__anext__")
    await telephony.aclose()


def test_compute_signature_matches_twilio_hmac_sha1_vector() -> None:
    token = "12345"  # noqa: S105 - public Twilio test vector
    url = "https://mycompany.com/myapp.php?foo=1&bar=2"
    params = {"CallSid": "CA1234567890ABCDE", "Caller": "+14158675309"}
    expected_data = url + "CallSidCA1234567890ABCDECaller+14158675309"
    expected = base64.b64encode(
        hmac.new(token.encode(), expected_data.encode(), hashlib.sha1).digest()
    ).decode()
    assert compute_signature(token, url, params) == expected
    assert validate_signature(token, url, params, expected) is True
    assert validate_signature(token, url, params, "wrong") is False


FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "twilio"


def _load_jsonl(name: str) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in (FIXTURES / name).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


async def test_recorded_fixture_replays_to_audio_dtmf_and_hangup() -> None:
    messages = _load_jsonl("session_dtmf_mark.jsonl")
    telephony, _socket = _telephony(messages)
    await telephony.start()
    events = [event async for event in telephony.inbound()]
    frames = [event for event in events if isinstance(event, AudioIn)]
    media = [item for item in messages if item["event"] == "media"]
    assert len(frames) == len(media)
    assert all(len(frame.pcm16) == 320 for frame in frames)
    assert [event.digit for event in events if isinstance(event, DtmfIn)] == ["2"]
    assert isinstance(events[-1], HangupIn)


async def test_outbound_sequence_matches_documentation() -> None:
    telephony, socket = _telephony(_load_jsonl("session_basic.jsonl"))
    await telephony.start()
    await telephony.send_audio(b"\x01\x00" * 160)
    await telephony.mark_sentence(0)
    await telephony.clear_playback()
    assert [item["event"] for item in socket.sent] == ["media", "mark", "clear"]
    media = socket.sent[0]["media"]["payload"]
    assert len(base64.b64decode(media)) == 160


async def test_frames_from_another_stream_are_ignored() -> None:
    foreign = _media(b"\x01\x00" * 160)
    foreign["streamSid"] = "MZanotherstream"
    telephony, _socket = _telephony([_start_payload(), foreign, _event("stop")])
    await telephony.start()
    events = [event async for event in telephony.inbound()]
    assert not [event for event in events if isinstance(event, AudioIn)]
    assert isinstance(events[-1], HangupIn)


async def test_inbound_mark_is_acknowledged_as_a_schema_event() -> None:
    telephony, _socket = _telephony(
        [
            _start_payload(),
            _event("mark", mark={"name": "sentence-0"}),
            _event("stop"),
        ]
    )
    await telephony.start()
    events = [event async for event in telephony.inbound()]
    assert isinstance(events[-1], HangupIn)


async def test_odd_mulaw_chunk_sizes_are_reassembled_into_20ms_frames() -> None:
    samples = (np.arange(320) * 37 - 5000).astype(np.int16)
    encoded = mulaw_encode(samples)
    # 7 + 13 + 100 + 40 μ-law bytes = 160 samples exactly.
    sizes = (7, 13, 100, 40)
    frames = _load_jsonl("session_basic.jsonl")[:2]
    for size in sizes:
        frames.append(
            {
                "event": "media",
                "sequenceNumber": "2",
                "streamSid": STREAM_SID,
                "media": {"payload": base64.b64encode(encoded[:size]).decode("ascii")},
            }
        )
        encoded = encoded[size:]
    telephony = TwilioMediaTelephony(FakeTwilioSocket(frames), clock=FakeClock(DEMO_NOW))
    await telephony.start()
    events = [event async for event in telephony.inbound()]
    audio = [event.pcm16 for event in events if isinstance(event, AudioIn)]
    assert len(audio) == 1
    assert len(audio[0]) == 320
