"""Clock port implementations (D32) used by services, sessions and tests."""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Guayaquil")
DEMO_NOW = datetime(2026, 12, 1, 9, 0, tzinfo=TZ)


class Clock(Protocol):
    """Time source; ``now`` is always timezone-aware in Guayaquil time."""

    def now(self) -> datetime: ...  # pragma: no cover - interface stub

    def monotonic(self) -> float: ...  # pragma: no cover - interface stub

    async def sleep(self, seconds: float) -> None: ...  # pragma: no cover - interface stub


class SystemClock:
    """Real wall clock and real monotonic clock."""

    def now(self) -> datetime:
        return datetime.now(TZ)

    def monotonic(self) -> float:
        return time.monotonic()

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)


class OffsetClock:
    """Demo clock: starts at ``base`` and advances with real monotonic time."""

    def __init__(self, base: datetime) -> None:
        self._base = base
        self._started_at = time.monotonic()

    def now(self) -> datetime:
        return self._base + timedelta(seconds=time.monotonic() - self._started_at)

    def monotonic(self) -> float:
        return time.monotonic()

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)


class FakeClock:
    """Manually advanced clock for deterministic tests."""

    def __init__(self, now: datetime) -> None:
        self._now = now
        self._monotonic = 0.0

    def now(self) -> datetime:
        return self._now

    def monotonic(self) -> float:
        return self._monotonic

    def advance(self, seconds: float) -> None:
        self._now += timedelta(seconds=seconds)
        self._monotonic += seconds

    def set(self, now: datetime) -> None:
        self._now = now

    async def sleep(self, seconds: float) -> None:
        self.advance(seconds)
