"""InMemoryEventBus replay and filtering (D27, T14)."""

from __future__ import annotations

import asyncio

from clinic_voice_agent.application.event_bus import InMemoryEventBus
from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock


async def test_emit_subscribe_and_replay() -> None:
    bus = InMemoryEventBus(FakeClock(DEMO_NOW))
    first = bus.emit("call.started", "C1", {"channel": "browser"})
    second = bus.emit("call.state", "C2", {"value": "listening"})
    assert (first, second) == (1, 2)
    replayed = [event async for event in _take(bus.subscribe(None, 1), 1)]
    assert replayed[0].id == 2
    assert replayed[0].call_id == "C2"
    assert bus.last_event_id == 2


async def test_subscribe_filters_by_call_and_receives_live() -> None:
    bus = InMemoryEventBus(FakeClock(DEMO_NOW))
    iterator = bus.subscribe("C1", None)
    task = asyncio.create_task(_first(iterator))
    await asyncio.sleep(0)
    bus.emit("call.started", "C2", {})
    bus.emit("call.started", "C1", {"channel": "sip"})
    event = await asyncio.wait_for(task, 1)
    assert event.call_id == "C1"
    await iterator.aclose()
    assert bus.subscriber_count == 0


async def test_ring_buffer_is_bounded() -> None:
    bus = InMemoryEventBus(FakeClock(DEMO_NOW), max_events=3)
    for index in range(5):
        bus.emit("call.started", f"C{index}", {})
    events = bus.events()
    assert [event.id for event in events] == [3, 4, 5]


async def _first(iterator):
    return await iterator.__anext__()


async def _take(iterator, count: int):
    for _ in range(count):
        yield await iterator.__anext__()
