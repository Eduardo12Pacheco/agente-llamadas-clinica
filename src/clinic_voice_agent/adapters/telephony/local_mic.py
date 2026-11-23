"""Local microphone/speaker telephony with the optional ``[mic]`` extra (S4, T13).

``sounddevice`` is imported lazily; a missing module, missing PortAudio library
or an unusable device raises :class:`MicUnavailable`, which the CLI maps to exit
code 3 with an actionable hint. Unit tests inject a fake module through
``sys.modules`` and never touch real hardware.
"""

from __future__ import annotations

import asyncio
import contextlib
import uuid
from collections.abc import AsyncIterator
from typing import Any

from clinic_voice_agent.domain.audio.pcm import frame_size_bytes
from clinic_voice_agent.domain.clock import Clock, SystemClock
from clinic_voice_agent.domain.models import (
    AudioIn,
    CallInfo,
    ChannelKind,
    HangupIn,
    InboundEvent,
)

TARGET_RATE = 16000
FRAME_BYTES = frame_size_bytes(TARGET_RATE, 20)
FRAME_S = 0.02

INSTALL_HINT = (
    "install the microphone extra with 'pip install \"agente-llamadas-clinica[mic]\"' "
    "and on Linux install libportaudio2"
)


class MicUnavailable(RuntimeError):
    """The optional microphone stack (sounddevice/PortAudio) is unavailable."""


def import_sounddevice() -> Any:
    """Import ``sounddevice`` or raise a typed, actionable error."""
    try:
        import sounddevice  # noqa: PLC0415 - optional extra, imported lazily
    except (ImportError, OSError) as error:  # pragma: no cover - platform dependent
        raise MicUnavailable(
            f"microphone support is not available: {error}; {INSTALL_HINT}"
        ) from error
    return sounddevice


class LocalMicTelephony:
    """Full-duplex local audio through ``sounddevice.RawStream``."""

    channel = ChannelKind.MIC
    wire_sample_rate = TARGET_RATE
    supports_dtmf = False

    def __init__(
        self,
        input_device: int | str | None = None,
        output_device: int | str | None = None,
        *,
        clock: Clock | None = None,
        sounddevice_module: Any = None,
    ) -> None:
        self._input_device = input_device
        self._output_device = output_device
        self._clock = clock or SystemClock()
        self._sd = sounddevice_module
        self._loop: asyncio.AbstractEventLoop | None = None
        self._queue: asyncio.Queue[InboundEvent | None] = asyncio.Queue()
        self._input: Any = None
        self._output: Any = None
        self._info: CallInfo | None = None
        self._closed = False
        self.sent_frames: list[bytes] = []
        self.cleared = 0
        self.hangup_reason: str | None = None

    @property
    def info(self) -> CallInfo | None:
        return self._info

    async def start(self) -> CallInfo:
        """Open the microphone and speaker streams."""
        if self._info is not None:
            return self._info
        self._loop = asyncio.get_running_loop()
        module = self._sd or import_sounddevice()
        self._sd = module
        try:
            self._input = module.RawInputStream(
                samplerate=TARGET_RATE,
                channels=1,
                dtype="int16",
                blocksize=FRAME_BYTES // 2,
                device=self._input_device,
                callback=self._on_audio,
            )
            self._input.start()
            self._output = module.RawOutputStream(
                samplerate=TARGET_RATE,
                channels=1,
                dtype="int16",
                blocksize=FRAME_BYTES // 2,
                device=self._output_device,
            )
            self._output.start()
        except Exception as error:
            await self.aclose()
            raise MicUnavailable(
                f"cannot open the audio devices: {error}; {INSTALL_HINT}"
            ) from error
        self._info = CallInfo(
            call_id=f"mic-{uuid.uuid4()}",
            channel=self.channel,
            caller_label="local-microphone",
            started_at=self._clock.now(),
        )
        return self._info

    def _on_audio(self, indata: Any, frames: int, time_info: Any, status: Any) -> None:
        del frames, time_info, status
        loop = self._loop
        if loop is None or self._closed:
            return
        payload = bytes(indata)
        loop.call_soon_threadsafe(self._queue.put_nowait, AudioIn(pcm16=payload))

    def inbound(self) -> AsyncIterator[InboundEvent]:
        return self._iterate()

    async def _iterate(self) -> AsyncIterator[InboundEvent]:
        if not self._info:
            await self.start()
        while True:
            event = await self._queue.get()
            if event is None:
                return
            yield event

    async def send_audio(self, frame_pcm16: bytes) -> None:
        if len(frame_pcm16) != FRAME_BYTES:
            raise ValueError(f"frame must be exactly {FRAME_BYTES} bytes at {TARGET_RATE} Hz")
        self.sent_frames.append(frame_pcm16)
        if self._output is not None:
            await asyncio.to_thread(self._output.write, frame_pcm16)

    async def clear_playback(self) -> None:
        self.cleared += 1
        if self._output is not None:
            with contextlib.suppress(Exception):
                self._output.abort()

    async def transfer(self, target: str) -> bool:
        del target
        return False

    async def hangup(self, reason: str) -> None:
        if self._closed:
            return
        self._closed = True
        self.hangup_reason = reason
        self._queue.put_nowait(HangupIn(reason=reason))
        self._queue.put_nowait(None)

    async def aclose(self) -> None:
        self._closed = True
        for stream in (self._input, self._output):
            if stream is not None:
                with contextlib.suppress(Exception):
                    stream.stop()
                with contextlib.suppress(Exception):
                    stream.close()
        self._input = None
        self._output = None
        self._queue.put_nowait(None)


__all__ = ["FRAME_BYTES", "LocalMicTelephony", "MicUnavailable", "import_sounddevice"]
