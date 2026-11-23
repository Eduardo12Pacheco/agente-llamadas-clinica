"""In-process realtime event bus with a bounded replay buffer (D27, T14).

The API mirrors every call event onto this bus and the SSE endpoint replays the
last events after a reconnect through ``Last-Event-ID``. Subscribers receive
events on their own ``asyncio.Queue``; a slow consumer loses events rather than
blocking the voice pipeline.
"""

from __future__ import annotations

import asyncio
import threading
from collections import deque
from collections.abc import AsyncIterator, Mapping
from typing import Any

from clinic_voice_agent.domain.clock import Clock
from clinic_voice_agent.domain.models import Event


class _Subscriber:
    """One live SSE/WS consumer of the bus."""

    __slots__ = ("call_id", "loop", "queue")

    def __init__(self, call_id: str | None, loop: asyncio.AbstractEventLoop) -> None:
        self.call_id = call_id
        self.loop = loop
        self.queue: asyncio.Queue[Event] = asyncio.Queue()


class InMemoryEventBus:
    """Thread-safe event bus with a 500-event ring buffer (D27)."""

    def __init__(self, clock: Clock, *, max_events: int = 500) -> None:
        self._clock = clock
        self._max_events = max_events
        self._events: deque[Event] = deque(maxlen=max_events)
        self._subscribers: list[_Subscriber] = []
        self._next_id = 1
        self._lock = threading.Lock()

    @property
    def last_event_id(self) -> int:
        """Return the id of the newest event (0 when empty)."""
        with self._lock:
            return self._next_id - 1

    def events(self, *, call_id: str | None = None, after: int | None = None) -> list[Event]:
        """Return buffered events filtered by call and/or id (oldest first)."""
        with self._lock:
            snapshot = list(self._events)
        return [
            event
            for event in snapshot
            if (call_id is None or event.call_id == call_id) and (after is None or event.id > after)
        ]

    def emit(self, type: str, call_id: str | None, data: Mapping[str, Any]) -> int:
        """Append one event and fan it out to every matching subscriber."""
        with self._lock:
            event = Event(
                id=self._next_id,
                ts=self._clock.now(),
                type=type,
                call_id=call_id,
                data=dict(data),
            )
            self._next_id += 1
            self._events.append(event)
            targets = [
                subscriber
                for subscriber in self._subscribers
                if subscriber.call_id is None or subscriber.call_id == call_id
            ]
        for subscriber in targets:
            self._deliver(subscriber, event)
        return event.id

    @staticmethod
    def _deliver(subscriber: _Subscriber, event: Event) -> None:
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is subscriber.loop:
            subscriber.queue.put_nowait(event)
            return
        subscriber.loop.call_soon_threadsafe(subscriber.queue.put_nowait, event)

    def subscribe(self, call_id: str | None, last_event_id: int | None) -> AsyncIterator[Event]:
        """Return an async iterator of live (and optionally replayed) events."""
        return self._stream(call_id, last_event_id)

    async def _stream(self, call_id: str | None, last_event_id: int | None) -> AsyncIterator[Event]:
        subscriber = _Subscriber(call_id, asyncio.get_running_loop())
        replay = (
            self.events(call_id=call_id, after=last_event_id) if last_event_id is not None else []
        )
        with self._lock:
            self._subscribers.append(subscriber)
        try:
            for event in replay:
                yield event
            while True:
                yield await subscriber.queue.get()
        finally:
            with self._lock:
                if subscriber in self._subscribers:
                    self._subscribers.remove(subscriber)

    @property
    def subscriber_count(self) -> int:
        """Number of attached consumers (tests and readiness diagnostics)."""
        with self._lock:
            return len(self._subscribers)


__all__ = ["InMemoryEventBus"]
