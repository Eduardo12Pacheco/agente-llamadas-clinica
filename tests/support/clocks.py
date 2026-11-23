"""Virtual asynchronous clock for deterministic pacing and timeout tests (D32).

``sleep`` registers a wake-up on a heap instead of waiting for real time; the
test drives time forward with ``run_for``.
"""

from __future__ import annotations

import asyncio
import heapq
from datetime import datetime, timedelta


class VirtualClock:
    """Asynchronous clock whose time only advances when the test says so."""

    def __init__(self, start: datetime) -> None:
        self._start = start
        self._now = start
        self._monotonic = 0.0
        self._wakeups: list[tuple[datetime, int, asyncio.Future[None]]] = []
        self._sequence = 0

    def now(self) -> datetime:
        return self._now

    def monotonic(self) -> float:
        return self._monotonic

    async def sleep(self, seconds: float) -> None:
        if seconds <= 0:
            await asyncio.sleep(0)
            return
        loop = asyncio.get_running_loop()
        future: asyncio.Future[None] = loop.create_future()
        self._sequence += 1
        heapq.heappush(
            self._wakeups,
            (self._now + timedelta(seconds=seconds), self._sequence, future),
        )
        try:
            await future
        except asyncio.CancelledError:
            future.cancel()
            raise

    async def run_for(self, seconds: float) -> None:
        """Advance virtual time up to ``seconds`` from now, resolving wake-ups."""
        horizon = self._now + timedelta(seconds=seconds)
        while True:
            for _ in range(3):
                await asyncio.sleep(0)
            if not self._wakeups:
                break
            target, _, future = self._wakeups[0]
            if target > horizon:
                break
            heapq.heappop(self._wakeups)
            if future.done():
                continue
            self._advance_to(target)
            future.set_result(None)
        self._advance_to(horizon)

    def _advance_to(self, target: datetime) -> None:
        if target <= self._now:
            return
        self._monotonic += (target - self._now).total_seconds()
        self._now = target
