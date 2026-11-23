"""LocalMicTelephony with an injected fake sounddevice module (T13, S4)."""

from __future__ import annotations

import sys

import pytest

from clinic_voice_agent.adapters.telephony.local_mic import (
    FRAME_BYTES,
    LocalMicTelephony,
    MicUnavailable,
    import_sounddevice,
)
from clinic_voice_agent.domain.clock import DEMO_NOW
from clinic_voice_agent.domain.models import AudioIn, HangupIn
from tests.support.clocks import VirtualClock


class _FakeStream:
    def __init__(self, **kwargs: object) -> None:
        self.kwargs = kwargs
        self.started = False
        self.stopped = False
        self.closed = False
        self.aborted = False
        self.written: list[bytes] = []

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True

    def close(self) -> None:
        self.closed = True

    def abort(self) -> None:
        self.aborted = True

    def write(self, frame: bytes) -> None:
        self.written.append(frame)


class _FakeSoundDevice:
    def __init__(self) -> None:
        self.inputs: list[_FakeStream] = []
        self.outputs: list[_FakeStream] = []

    def RawInputStream(self, **kwargs: object) -> _FakeStream:
        stream = _FakeStream(**kwargs)
        self.inputs.append(stream)
        return stream

    def RawOutputStream(self, **kwargs: object) -> _FakeStream:
        stream = _FakeStream(**kwargs)
        self.outputs.append(stream)
        return stream


async def test_local_mic_streams_frames_and_playback() -> None:
    module = _FakeSoundDevice()
    telephony = LocalMicTelephony(clock=VirtualClock(DEMO_NOW), sounddevice_module=module)
    info = await telephony.start()
    assert info.channel.value == "mic"
    callback = module.inputs[0].kwargs["callback"]
    assert callable(callback)
    callback(bytes([1, 0]) * 320, 320, None, None)
    stream = telephony.inbound()
    event = await stream.__anext__()
    assert isinstance(event, AudioIn)
    assert len(event.pcm16) == FRAME_BYTES
    await telephony.send_audio(bytes(FRAME_BYTES))
    await telephony.clear_playback()
    assert module.outputs[0].written == [bytes(FRAME_BYTES)]
    assert module.outputs[0].aborted is True
    await telephony.hangup("caller_hangup")
    assert isinstance(await stream.__anext__(), HangupIn)
    await telephony.aclose()
    assert module.inputs[0].stopped
    assert module.inputs[0].closed


async def test_local_mic_rejects_wrong_frame_size() -> None:
    telephony = LocalMicTelephony(
        clock=VirtualClock(DEMO_NOW), sounddevice_module=_FakeSoundDevice()
    )
    await telephony.start()
    with pytest.raises(ValueError, match="frame"):
        await telephony.send_audio(b"\x00" * 10)
    await telephony.aclose()


def test_missing_sounddevice_raises_actionable_error(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "sounddevice", None)
    with pytest.raises(MicUnavailable, match="libportaudio2"):
        import_sounddevice()
