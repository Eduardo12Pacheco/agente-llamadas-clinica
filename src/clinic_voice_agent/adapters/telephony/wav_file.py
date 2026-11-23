"""WAV-file telephony: replay a caller recording and capture the reply (S30, T13)."""

from __future__ import annotations

import asyncio
import contextlib
import uuid
import wave
from collections.abc import AsyncIterator
from pathlib import Path

import numpy as np

from clinic_voice_agent.domain.audio.pcm import frame_size_bytes, split_frames
from clinic_voice_agent.domain.audio.resample import resample_pcm16
from clinic_voice_agent.domain.clock import Clock, SystemClock
from clinic_voice_agent.domain.models import (
    AudioIn,
    CallInfo,
    ChannelKind,
    HangupIn,
    InboundEvent,
)

TARGET_RATE = 16000
PCM16_BYTES = 2
FRAME_BYTES = frame_size_bytes(TARGET_RATE, 20)
FRAME_S = 0.02
IDLE_TIMEOUT_S = 30.0


def read_wav_mono_16k(path: Path) -> bytes:
    """Read any PCM WAV, mix to mono and resample to 16 kHz PCM16."""
    with wave.open(str(path), "rb") as handle:
        channels = handle.getnchannels()
        width = handle.getsampwidth()
        rate = handle.getframerate()
        raw = handle.readframes(handle.getnframes())
    if width != PCM16_BYTES:
        raise ValueError("only 16-bit PCM WAV files are supported")
    samples = np.frombuffer(raw, dtype="<i2")
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1).astype(np.int16)
    pcm = samples.astype("<i2").tobytes()
    return resample_pcm16(pcm, rate, TARGET_RATE)


def write_wav_16k(path: Path, frames: list[bytes]) -> None:
    """Write collected 16 kHz mono PCM16 frames as a WAV file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(TARGET_RATE)
        handle.writeframes(b"".join(frames))


class WavFileTelephony:
    """Play a caller WAV into the session and collect the agent reply WAV."""

    channel = ChannelKind.WAV
    wire_sample_rate = TARGET_RATE
    supports_dtmf = False

    def __init__(  # noqa: PLR0913 - channel wiring options
        self,
        path: Path,
        out_path: Path | None = None,
        *,
        clock: Clock | None = None,
        realtime: bool = False,
        trailing_silence_ms: int = 1500,
        caller_label: str | None = None,
    ) -> None:
        self._path = Path(path)
        self._out_path = Path(out_path) if out_path is not None else None
        self._clock = clock or SystemClock()
        self._realtime = realtime
        self._trailing_frames = max(0, _frames_for_ms(trailing_silence_ms))
        self._caller_label = caller_label or f"wav:{self._path.name}"
        self._idle = asyncio.Event()
        self._started = False
        self._closed = False
        self._info: CallInfo | None = None
        self.sent_frames: list[bytes] = []
        self.cleared = 0
        self.hangup_reason: str | None = None

    @property
    def info(self) -> CallInfo | None:
        return self._info

    async def start(self) -> CallInfo:
        """Read the caller WAV and prepare the call metadata."""
        if self._info is not None:
            return self._info
        if not self._path.is_file():
            raise FileNotFoundError(self._path)
        read_wav_mono_16k(self._path)  # validate before accepting the call
        self._started = True
        self._info = CallInfo(
            call_id=f"wav-{uuid.uuid4()}",
            channel=self.channel,
            caller_label=self._caller_label,
            started_at=self._clock.now(),
        )
        return self._info

    def inbound(self) -> AsyncIterator[InboundEvent]:
        return self._iterate()

    async def _iterate(self) -> AsyncIterator[InboundEvent]:
        if not self._started:
            await self.start()
        pcm = read_wav_mono_16k(self._path)
        for frame in split_frames(pcm, FRAME_BYTES):
            if self._closed:
                break
            yield AudioIn(pcm16=frame)
            if self._realtime:
                await self._clock.sleep(FRAME_S)
        for _ in range(self._trailing_frames):
            if self._closed:
                break
            yield AudioIn(pcm16=bytes(FRAME_BYTES))
            if self._realtime:
                await self._clock.sleep(FRAME_S)
        if not self._closed and not self._idle.is_set():
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._idle.wait(), timeout=IDLE_TIMEOUT_S)
        yield HangupIn(reason=self.hangup_reason or "eof")

    async def send_audio(self, frame_pcm16: bytes) -> None:
        if len(frame_pcm16) != FRAME_BYTES:
            raise ValueError(f"frame must be exactly {FRAME_BYTES} bytes at {TARGET_RATE} Hz")
        self.sent_frames.append(frame_pcm16)

    async def clear_playback(self) -> None:
        self.cleared += 1

    async def transfer(self, target: str) -> bool:
        del target
        return False

    def notify_idle(self) -> None:
        """The session returned to listening: release the end-of-file hangup."""
        self._idle.set()

    async def hangup(self, reason: str) -> None:
        if not self._closed:
            self._closed = True
            self.hangup_reason = reason
            self._idle.set()

    async def aclose(self) -> None:
        if not self._closed:
            self._closed = True
            self._idle.set()
        if self._out_path is not None:
            write_wav_16k(self._out_path, self.sent_frames)


def _frames_for_ms(trailing_silence_ms: int) -> int:
    """Frames needed for ``trailing_silence_ms`` of 20 ms audio (ceil)."""
    return -(-trailing_silence_ms // 20)


__all__ = [
    "FRAME_BYTES",
    "WavFileTelephony",
    "read_wav_mono_16k",
    "write_wav_16k",
]
