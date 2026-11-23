"""Tests for the clock implementations and the virtual test clock (S36)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from clinic_voice_agent.domain import clock as clock_module
from clinic_voice_agent.domain.clock import (
    DEMO_NOW,
    TZ,
    FakeClock,
    OffsetClock,
    SystemClock,
)
from tests.support.clocks import VirtualClock

NEW_YORK = ZoneInfo("America/New_York")


def test_demo_now_is_tuesday_nine_am_in_guayaquil() -> None:
    assert datetime(2026, 12, 1, 9, 0, tzinfo=TZ) == DEMO_NOW
    assert DEMO_NOW.tzinfo == ZoneInfo("America/Guayaquil")
    assert DEMO_NOW.utcoffset() == timedelta(hours=-5)
    assert DEMO_NOW.weekday() == 1  # Tuesday


def test_system_clock_returns_aware_guayaquil_time() -> None:
    clock = SystemClock()
    now = clock.now()
    assert now.tzinfo is not None
    assert now.utcoffset() == timedelta(hours=-5)
    assert clock.monotonic() > 0


async def test_system_clock_sleep_yields() -> None:
    clock = SystemClock()
    await clock.sleep(0)
    assert clock.monotonic() > 0


def test_offset_clock_advances_from_base(monkeypatch: pytest.MonkeyPatch) -> None:
    values = iter([100.0, 100.0, 105.5])
    monkeypatch.setattr(clock_module.time, "monotonic", lambda: next(values))
    base = datetime(2026, 12, 1, 9, 0, tzinfo=TZ)
    clock = OffsetClock(base)
    assert clock.monotonic() == 100.0
    assert clock.now() == base + timedelta(seconds=5.5)


async def test_offset_clock_sleep_uses_real_time(monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr(clock_module.asyncio, "sleep", fake_sleep)
    clock = OffsetClock(DEMO_NOW)
    await clock.sleep(0.25)
    assert sleeps == [0.25]


def test_fake_clock_advance_and_set() -> None:
    clock = FakeClock(DEMO_NOW)
    assert clock.now() == DEMO_NOW
    assert clock.monotonic() == 0.0
    clock.advance(90)
    assert clock.now() == DEMO_NOW + timedelta(seconds=90)
    assert clock.monotonic() == 90.0
    other = datetime(2027, 1, 1, 10, 30, tzinfo=NEW_YORK)
    clock.set(other)
    assert clock.now() == other
    assert clock.monotonic() == 90.0


async def test_fake_clock_sleep_is_instant() -> None:
    clock = FakeClock(DEMO_NOW)
    await clock.sleep(3600)
    assert clock.now() == DEMO_NOW + timedelta(hours=1)
    assert clock.monotonic() == 3600.0


async def test_virtual_clock_resolves_sleeps_in_order() -> None:
    clock = VirtualClock(DEMO_NOW)
    resolved: list[tuple[str, datetime]] = []

    async def waiter(name: str, seconds: int) -> None:
        await clock.sleep(seconds)
        resolved.append((name, clock.now()))

    tasks = [
        asyncio.create_task(waiter("late", 2)),
        asyncio.create_task(waiter("early", 1)),
    ]
    await clock.run_for(3)
    await asyncio.gather(*tasks)

    assert [name for name, _ in resolved] == ["early", "late"]
    assert resolved[0][1] == DEMO_NOW + timedelta(seconds=1)
    assert resolved[1][1] == DEMO_NOW + timedelta(seconds=2)
    assert clock.now() == DEMO_NOW + timedelta(seconds=3)
    assert clock.monotonic() == 3.0


async def test_virtual_clock_does_not_resolve_sleeps_past_the_horizon() -> None:
    clock = VirtualClock(DEMO_NOW)
    done = False

    async def waiter() -> None:
        nonlocal done
        await clock.sleep(10)
        done = True

    task = asyncio.create_task(waiter())
    await clock.run_for(5)
    assert done is False
    assert clock.now() == DEMO_NOW + timedelta(seconds=5)

    await clock.run_for(5)
    await task
    assert done is True
    assert clock.now() == DEMO_NOW + timedelta(seconds=10)


async def test_virtual_clock_zero_second_sleep_and_cancellation() -> None:
    clock = VirtualClock(DEMO_NOW)
    await clock.sleep(0)
    assert clock.now() == DEMO_NOW

    async def cancelled() -> None:
        await clock.sleep(60)

    task = asyncio.create_task(cancelled())
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await clock.run_for(60)
    assert clock.now() == DEMO_NOW + timedelta(seconds=60)
