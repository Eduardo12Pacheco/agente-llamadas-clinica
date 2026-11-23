"""Server-Sent Events endpoint with replay (D27, T14)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any, cast

from fastapi import APIRouter, Header, Request
from fastapi.responses import StreamingResponse

from clinic_voice_agent.adapters.api.deps import AuthDep, StateDep

router = APIRouter(tags=["events"])

PING_SECONDS = 15.0
SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def _format(event_id: int, event_type: str, payload: str) -> str:
    return f"id: {event_id}\nevent: {event_type}\ndata: {payload}\n\n"


async def _stream(
    state: StateDep,
    call_id: str | None,
    last_event_id: int | None,
    request: Request,
) -> AsyncIterator[str]:
    iterator = cast(Any, state.events.subscribe(call_id, last_event_id))
    yield ": connected\n\n"
    try:
        while True:
            try:
                event = await asyncio.wait_for(iterator.__anext__(), PING_SECONDS)
            except TimeoutError:
                yield ": ping\n\n"
                continue
            except StopAsyncIteration:
                return
            payload = {
                "id": event.id,
                "ts": event.ts.isoformat(),
                "type": event.type,
                "call_id": event.call_id,
                "data": dict(event.data),
            }
            yield _format(event.id, event.type, json.dumps(payload, ensure_ascii=False))
    finally:
        await iterator.aclose()


@router.get("/events")
async def stream_events(
    request: Request,
    state: StateDep,
    context: AuthDep,
    call_id: str | None = None,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
) -> StreamingResponse:
    """Stream realtime events as SSE; replays events after ``Last-Event-ID``."""
    del context
    try:
        parsed = int(last_event_id) if last_event_id is not None else None
    except ValueError:
        parsed = None
    return StreamingResponse(
        _stream(state, call_id, parsed, request),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


__all__ = ["router"]
