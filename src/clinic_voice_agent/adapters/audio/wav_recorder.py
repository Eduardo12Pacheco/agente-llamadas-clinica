"""Two-channel call recorder aligned to the 20 ms frame clock (D21, T16).

The left channel is the caller and the right channel the agent; both are 16 kHz
PCM16. Frames are placed on an absolute frame timeline derived from the
injected monotonic clock, so a half-duplex turn keeps its real position and the
missing side is padded with silence. Recording is only opened after the spoken
consent; every I/O error is logged and never interrupts the call.
"""

from __future__ import annotations

import contextlib
import os
import stat
import wave
from pathlib import Path
from typing import Any

import numpy as np
import structlog

from clinic_voice_agent.domain.clock import Clock

SAMPLE_RATE = 16000
CHANNELS = 2
SAMPLE_WIDTH = 2
FRAME_MS = 20
FRAME_SAMPLES = SAMPLE_RATE * FRAME_MS // 1000  # 320
FRAME_BYTES = FRAME_SAMPLES * SAMPLE_WIDTH  # 640
_SILENCE = bytes(FRAME_BYTES)

logger = structlog.get_logger(__name__)


class WavRecorder:
    """Write one 2-channel 16 kHz WAV file per call (``RecorderPort``, D21)."""

    def __init__(
        self,
        directory: Path,
        *,
        clock: Clock,
        sample_rate: int = SAMPLE_RATE,
        frame_ms: int = FRAME_MS,
    ) -> None:
        self._directory = Path(directory)
        self._clock = clock
        self._sample_rate = sample_rate
        self._frame_ms = frame_ms
        self._frame_bytes = sample_rate * frame_ms // 1000 * SAMPLE_WIDTH
        self._writer: wave.Wave_write | None = None
        self._raw: Any = None
        self._path: Path | None = None
        self._t0 = 0.0
        self._slots: dict[int, list[bytes | None]] = {}
        self._last_written = -1
        self._failed = False

    def open(self, call_id: str) -> None:
        """Create ``<directory>/<call_id>.wav`` with 0600 permissions."""
        self.close()
        self._directory.mkdir(parents=True, exist_ok=True)
        path = self._directory / f"{call_id}.wav"
        try:
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            raw = os.fdopen(descriptor, "wb")
            writer = wave.open(raw, "wb")  # noqa: SIM115 - the writer owns the raw handle
            writer.setnchannels(CHANNELS)
            writer.setsampwidth(SAMPLE_WIDTH)
            writer.setframerate(self._sample_rate)
            writer.writeframes(b"")  # write the RIFF header eagerly
            if os.name == "posix":
                os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
        except OSError as error:
            self._failed = True
            logger.warning("recording.open_failed", call_id=call_id, error=str(error))
            return
        self._writer = writer
        self._raw = raw
        self._path = path
        self._t0 = self._clock.monotonic()
        self._slots.clear()
        self._last_written = -1
        self._failed = False

    def write(self, *, caller: bytes | None, agent: bytes | None) -> None:
        """Queue one 20 ms frame for the caller and/or the agent side."""
        if self._writer is None or self._failed:
            return
        caller_frame = self._valid(caller)
        agent_frame = self._valid(agent)
        if caller_frame is None and agent_frame is None:
            return
        base = max(self._last_written + 1, self._time_slot())
        slot = base
        while True:
            current = self._slots.setdefault(slot, [None, None])
            caller_busy = caller_frame is not None and current[0] is not None
            agent_busy = agent_frame is not None and current[1] is not None
            if not caller_busy and not agent_busy:
                break
            slot += 1
        if caller_frame is not None:
            self._slots[slot][0] = caller_frame
        if agent_frame is not None:
            self._slots[slot][1] = agent_frame
        self._flush_before(base)

    def close(self) -> Path | None:
        """Flush the remaining suffix, close the file and return its path."""
        path = self._path
        if self._writer is None:
            self._path = None
            return None
        if not self._failed:
            self._flush_all()
        with contextlib.suppress(OSError, wave.Error):
            self._writer.close()
        if self._raw is not None:
            with contextlib.suppress(OSError):
                self._raw.close()
        self._writer = None
        self._raw = None
        self._path = None
        self._slots.clear()
        return path

    # -- internals --------------------------------------------------------
    def _valid(self, frame: bytes | None) -> bytes | None:
        if not frame:
            return None
        if len(frame) == self._frame_bytes:
            return frame
        if len(frame) < self._frame_bytes:
            return frame + bytes(self._frame_bytes - len(frame))
        return frame[: self._frame_bytes]

    def _time_slot(self) -> int:
        elapsed = max(0.0, self._clock.monotonic() - self._t0)
        return int(elapsed * 1000.0 // self._frame_ms)

    def _flush_before(self, limit: int) -> None:
        for slot in sorted(index for index in self._slots if index < limit):
            self._write_slot(slot)
            del self._slots[slot]

    def _flush_all(self) -> None:
        for slot in sorted(self._slots):
            self._write_slot(slot)
        self._slots.clear()

    def _write_slot(self, slot: int) -> None:
        if self._failed or self._writer is None:
            return
        while self._last_written + 1 < slot:
            self._write_frames(None, None)
        caller, agent = self._slots.get(slot, [None, None])
        self._write_frames(caller, agent)

    def _write_frames(self, caller: bytes | None, agent: bytes | None) -> None:
        if self._writer is None or self._failed:
            return
        left = np.frombuffer(caller or _SILENCE, dtype=np.int16)
        right = np.frombuffer(agent or _SILENCE, dtype=np.int16)
        interleaved = np.column_stack((left, right)).astype(np.int16)
        try:
            self._writer.writeframes(interleaved.tobytes())
        except (OSError, wave.Error, ValueError) as error:
            self._failed = True
            logger.warning(
                "recording.write_failed",
                path=str(self._path) if self._path is not None else None,
                error=str(error),
            )
            return
        self._last_written += 1


__all__ = ["CHANNELS", "FRAME_BYTES", "SAMPLE_RATE", "WavRecorder"]
