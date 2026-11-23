"""Assemble arbitrary byte chunks into fixed-size audio frames (S21)."""

from __future__ import annotations


class FrameAssembler:
    """Accumulate arbitrary chunks and emit only complete frames."""

    def __init__(self, frame_bytes: int) -> None:
        if frame_bytes <= 0 or frame_bytes % 2 != 0:
            raise ValueError("frame_bytes must be a positive even number")
        self._frame_bytes = frame_bytes
        self._buffer = bytearray()

    @property
    def frame_bytes(self) -> int:
        return self._frame_bytes

    @property
    def buffered_bytes(self) -> int:
        return len(self._buffer)

    def push(self, data: bytes) -> list[bytes]:
        """Append ``data`` and return every newly completed frame."""
        self._buffer.extend(data)
        frames: list[bytes] = []
        while len(self._buffer) >= self._frame_bytes:
            frames.append(bytes(self._buffer[: self._frame_bytes]))
            del self._buffer[: self._frame_bytes]
        return frames

    def flush(self, *, pad: bool = True) -> list[bytes]:
        """Emit (zero-padded) or drop the remaining partial frame and reset."""
        if not self._buffer:
            return []
        if not pad:
            self._buffer.clear()
            return []
        frame = bytes(self._buffer) + bytes(self._frame_bytes - len(self._buffer))
        self._buffer.clear()
        return [frame]


__all__ = ["FrameAssembler"]
