"""Absolute playback deadlines and pacing lead (S24, D11)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class PacedSchedule:
    """Absolute frame deadlines ``t0 + n * frame - lead``.

    The player starts the schedule with ``start(t0)`` and asks for the next
    deadline with ``advance()``; deadlines are in the same monotonic seconds as
    the clock used to obtain ``t0``. A lead of 5 frames means the first deadline
    is 100 ms before ``t0``, which lets the channel queue a small amount ahead
    of real time without ever exceeding the D11 100 ms budget.
    """

    frame_ms: int = 20
    lead_frames: int = 5
    _t0: float | None = field(default=None, init=False, repr=False)
    _index: int = field(default=0, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.frame_ms <= 0:
            raise ValueError("frame_ms must be positive")
        if self.lead_frames < 0:
            raise ValueError("lead_frames must not be negative")

    @property
    def frame_s(self) -> float:
        return self.frame_ms / 1000.0

    @property
    def lead_s(self) -> float:
        return self.lead_frames * self.frame_s

    @property
    def next_index(self) -> int:
        return self._index

    def start(self, t0: float) -> None:
        """Set the origin time and restart at frame zero."""
        self._t0 = float(t0)
        self._index = 0

    def deadline(self, index: int, t0: float | None = None) -> float:
        """Return the absolute deadline for ``index`` (negative indices allowed)."""
        if index < 0:
            raise ValueError("index must not be negative")
        origin = self._t0 if t0 is None else float(t0)
        if origin is None:
            raise RuntimeError("call start() before asking for a deadline")
        return origin + index * self.frame_s - self.lead_s

    def next_deadline(self) -> float:
        """Deadline of the frame that ``advance()`` would return next."""
        if self._t0 is None:
            raise RuntimeError("call start() before asking for a deadline")
        return self.deadline(self._index)

    def advance(self) -> float:
        """Return the current deadline and move to the next frame."""
        deadline = self.next_deadline()
        self._index += 1
        return deadline

    def reset(self) -> None:
        """Clear the origin; a subsequent ``start()`` is required."""
        self._t0 = None
        self._index = 0


__all__ = ["PacedSchedule"]
