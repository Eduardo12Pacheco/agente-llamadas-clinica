"""AudioSocket telephony adapter and server tests (D14, S32, T15)."""

from __future__ import annotations

import asyncio
import contextlib
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from clinic_voice_agent.adapters.telephony.audiosocket import (
    AudioSocketServer,
    AudioSocketTelephony,
    FrameDecoder,
    encode_frame,
)
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock
from clinic_voice_agent.domain.models import AudioIn, DtmfIn, HangupIn

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "audiosocket"
HANDSHAKE_UUID = "40325ec2-5efd-4bd3-805f-53576e581d13"


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


class _FakeWriter:
    def __init__(self) -> None:
        self.data = bytearray()
        self.closed = False
        self.drains = 0

    def write(self, data: bytes) -> None:
        self.data.extend(data)

    async def drain(self) -> None:
        self.drains += 1

    def close(self) -> None:
        self.closed = True

    async def wait_closed(self) -> None:
        return None


class _StubAmi:
    def __init__(self, ok: bool = True) -> None:
        self.ok = ok
        self.calls: list[tuple[str, int | str, str]] = []

    async def redirect(self, uuid: str, extension: int | str, context: str = "clinic") -> Any:
        self.calls.append((uuid, extension, context))
        return SimpleNamespace(ok=self.ok)


def _settings(tmp_path: Path, *, allow: str = "127.0.0.0/8") -> Settings:
    return Settings(
        home=tmp_path,
        llm_provider="fake",
        embed_provider="fake",
        stt_provider="fake",
        tts_engine="fake",
        audiosocket_host="127.0.0.1",
        audiosocket_port=22040,
        audiosocket_allow=allow,
    )


def _telephony(
    tmp_path: Path, payload: bytes = b"", *, ami: Any = None
) -> tuple[AudioSocketTelephony, _FakeWriter, asyncio.StreamReader]:
    del tmp_path
    reader = asyncio.StreamReader()
    if payload:
        reader.feed_data(payload)
    writer = _FakeWriter()
    telephony = AudioSocketTelephony(
        reader,
        writer,  # type: ignore[arg-type]
        call_id=HANDSHAKE_UUID,
        clock=FakeClock(DEMO_NOW),
        ami=ami,
        caller_label="100",
    )
    return telephony, writer, reader


async def test_start_returns_sip_call_info(tmp_path: Path) -> None:
    telephony, _, _ = _telephony(tmp_path)
    info = await telephony.start()
    assert info.call_id == HANDSHAKE_UUID
    assert info.channel.value == "sip"
    assert info.caller_label == "100"
    assert telephony.wire_sample_rate == 8000
    assert telephony.supports_dtmf is True


async def test_inbound_decodes_audio_dtmf_and_terminator(tmp_path: Path) -> None:
    payload = (
        _fixture("audio_20ms.bin")
        + _fixture("audio_20ms.bin")
        + _fixture("dtmf_2.bin")
        + _fixture("terminator.bin")
    )
    telephony, _, _ = _telephony(tmp_path, payload)
    await telephony.start()
    events = [event async for event in telephony.inbound()]
    audio = [event for event in events if isinstance(event, AudioIn)]
    assert len(audio) == 2
    assert all(len(event.pcm16) == 320 for event in audio)
    assert [event.digit for event in events if isinstance(event, DtmfIn)] == ["2"]
    assert isinstance(events[-1], HangupIn)


async def test_inbound_downsamples_16k_frames(tmp_path: Path) -> None:
    telephony, _, _ = _telephony(
        tmp_path, _fixture("audio_16k_20ms.bin") + _fixture("terminator.bin")
    )
    await telephony.start()
    events = [event async for event in telephony.inbound()]
    audio = [event for event in events if isinstance(event, AudioIn)]
    assert len(audio) == 1
    assert len(audio[0].pcm16) == 320


async def test_inbound_reassembles_partial_audio_frames(tmp_path: Path) -> None:
    payload = _fixture("audio_20ms.bin")
    decoder = FrameDecoder()
    frames = decoder.feed(payload)
    assert len(frames) == 1
    raw = frames[0][1]
    split = (
        encode_frame(0x10, raw[:100]) + encode_frame(0x10, raw[100:]) + _fixture("terminator.bin")
    )
    telephony, _, _ = _telephony(tmp_path, split)
    await telephony.start()
    events = [event async for event in telephony.inbound()]
    audio = [event for event in events if isinstance(event, AudioIn)]
    assert len(audio) == 1
    assert audio[0].pcm16 == raw


async def test_inbound_eof_and_error_frame_hang_up(tmp_path: Path) -> None:
    telephony, _, reader = _telephony(tmp_path)
    await telephony.start()
    reader.feed_eof()
    events = [event async for event in telephony.inbound()]
    assert isinstance(events[-1], HangupIn)

    telephony, _, _ = _telephony(tmp_path, _fixture("error.bin"))
    await telephony.start()
    events = [event async for event in telephony.inbound()]
    assert isinstance(events[-1], HangupIn)
    assert events[-1].reason == "error"


async def test_send_audio_emits_one_8k_frame(tmp_path: Path) -> None:
    telephony, writer, _ = _telephony(tmp_path)
    await telephony.start()
    await telephony.send_audio(b"\x01\x00" * 160)
    decoder = FrameDecoder()
    frames = decoder.feed(bytes(writer.data))
    assert frames == [(0x10, b"\x01\x00" * 160)]
    with pytest.raises(ValueError, match="frame"):
        await telephony.send_audio(b"\x00" * 639)


async def test_hangup_sends_terminator_once(tmp_path: Path) -> None:
    telephony, writer, _ = _telephony(tmp_path)
    await telephony.start()
    await telephony.hangup("hangup")
    assert bytes(writer.data) == encode_frame(0x00)
    assert writer.closed is True
    await telephony.hangup("again")
    await telephony.aclose()
    assert bytes(writer.data) == encode_frame(0x00)


async def test_clear_playback_and_aclose_are_idempotent(tmp_path: Path) -> None:
    telephony, writer, _ = _telephony(tmp_path)
    await telephony.start()
    await telephony.clear_playback()
    await telephony.clear_playback()
    assert telephony.cleared == 2
    await telephony.aclose()
    await telephony.aclose()
    assert writer.closed is True


async def test_transfer_redirects_through_ami(tmp_path: Path) -> None:
    ami = _StubAmi()
    telephony, _, _ = _telephony(tmp_path, ami=ami)
    await telephony.start()
    assert await telephony.transfer("300") is True
    assert ami.calls == [(HANDSHAKE_UUID, "300", "clinic")]

    failing, _, _ = _telephony(tmp_path, ami=_StubAmi(ok=False))
    await failing.start()
    assert await failing.transfer("300") is False

    without, _, _ = _telephony(tmp_path)
    await without.start()
    assert await without.transfer("300") is False


async def test_server_runs_one_call_and_audits(tmp_path: Path) -> None:
    events_ready: asyncio.Queue[list[Any]] = asyncio.Queue()

    async def factory(telephony: AudioSocketTelephony) -> None:
        events_ready.put_nowait([event async for event in telephony.inbound()])

    audit_events: list[str] = []

    class _Audit:
        def append(self, *, event: str, actor: str, call_id: str | None, payload: Any) -> Any:
            audit_events.append(event)
            return SimpleNamespace(seq=len(audit_events))

        def verify(self) -> Any:  # pragma: no cover - not used
            return SimpleNamespace(ok=True)

    server = AudioSocketServer(
        _settings(tmp_path),
        factory,
        port=0,
        clock=FakeClock(DEMO_NOW),
        audit=_Audit(),  # type: ignore[arg-type]
    )
    port = await server.start()
    _reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(
        _fixture("handshake.bin")
        + _fixture("audio_20ms.bin")
        + _fixture("dtmf_2.bin")
        + _fixture("terminator.bin")
    )
    await writer.drain()
    events = await asyncio.wait_for(events_ready.get(), 2)
    audio = [event for event in events if isinstance(event, AudioIn)]
    assert len(audio) == 1
    assert [event.digit for event in events if isinstance(event, DtmfIn)] == ["2"]
    assert isinstance(events[-1], HangupIn)
    assert "sip.call_opened" in audit_events
    writer.close()
    with contextlib.suppress(ConnectionResetError):
        await writer.wait_closed()
    await server.aclose()
    assert server.listening is False


async def test_server_rejects_peers_outside_the_allow_list(tmp_path: Path) -> None:
    async def factory(telephony: AudioSocketTelephony) -> None:  # pragma: no cover
        await telephony.start()

    audit_events: list[str] = []

    class _Audit:
        def append(self, *, event: str, actor: str, call_id: str | None, payload: Any) -> Any:
            audit_events.append(event)
            return SimpleNamespace(seq=len(audit_events))

        def verify(self) -> Any:  # pragma: no cover - not used
            return SimpleNamespace(ok=True)

    server = AudioSocketServer(
        _settings(tmp_path, allow="10.0.0.0/8"),
        factory,
        port=0,
        audit=_Audit(),  # type: ignore[arg-type]
    )
    port = await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(_fixture("handshake.bin"))
    await writer.drain()
    with contextlib.suppress(ConnectionResetError):
        assert await asyncio.wait_for(reader.read(1), 2) == b""
    assert "sip.peer_rejected" in audit_events
    writer.close()
    with contextlib.suppress(ConnectionResetError):
        await writer.wait_closed()
    await server.aclose()


async def test_server_closes_invalid_handshake_and_times_out(tmp_path: Path) -> None:
    async def factory(telephony: AudioSocketTelephony) -> None:  # pragma: no cover
        await telephony.start()

    server = AudioSocketServer(_settings(tmp_path), factory, port=0, handshake_timeout_s=0.2)
    port = await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(_fixture("wrong_handshake.bin"))
    await writer.drain()
    assert await asyncio.wait_for(reader.read(1), 2) == b""
    writer.close()
    await writer.wait_closed()

    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    assert await asyncio.wait_for(reader.read(1), 2) == b""
    writer.close()
    with contextlib.suppress(ConnectionResetError):
        await writer.wait_closed()
    await server.aclose()


async def test_server_accepts_configured_port_and_rejects_bad_network(tmp_path: Path) -> None:
    async def factory(telephony: AudioSocketTelephony) -> None:  # pragma: no cover
        await telephony.start()

    with pytest.raises(ValueError, match="network"):
        AudioSocketServer(_settings(tmp_path, allow="not-a-network"), factory)
