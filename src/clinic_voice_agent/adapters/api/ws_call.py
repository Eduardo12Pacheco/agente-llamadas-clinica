"""``/api/v1/ws/call``: browser call session with the D13 protocol (T14)."""

from __future__ import annotations

import asyncio
from urllib.parse import urlsplit

from fastapi import APIRouter
from starlette.websockets import WebSocket, WebSocketDisconnect

from clinic_voice_agent.adapters.api.auth import COOKIE_NAME
from clinic_voice_agent.adapters.api.deps import STATE_ATTR, AppState
from clinic_voice_agent.adapters.api.voice import build_session_components
from clinic_voice_agent.adapters.telephony.browser_ws import BrowserWsTelephony
from clinic_voice_agent.application.agent import CallEvent
from clinic_voice_agent.config import Settings

router = APIRouter(tags=["realtime"])

CLOSE_UNAUTHORIZED = 4401
CLOSE_FORBIDDEN_ORIGIN = 4403


def _origin_allowed(websocket: WebSocket, settings: Settings) -> bool:
    origin = websocket.headers.get("origin")
    if not origin:
        return False
    host = websocket.headers.get("host", "")
    allowed = {item.strip().rstrip("/") for item in settings.allowed_origins.split(",") if item}
    netloc = urlsplit(origin).netloc
    return netloc == host or origin.rstrip("/") in allowed


def _state(websocket: WebSocket) -> AppState:
    return getattr(websocket.app.state, STATE_ATTR)  # type: ignore[no-any-return]


@router.websocket("/ws/call")
async def ws_call(websocket: WebSocket) -> None:
    """Authenticate, accept, run one call and mirror its events (D13)."""
    state = _state(websocket)
    if state.auth.authenticate(websocket.cookies.get(COOKIE_NAME)) is None:
        await websocket.close(code=CLOSE_UNAUTHORIZED)
        return
    if not _origin_allowed(websocket, state.settings):
        await websocket.close(code=CLOSE_FORBIDDEN_ORIGIN)
        return
    await websocket.accept()
    telephony = BrowserWsTelephony(websocket, state.clock)
    try:
        info = await telephony.start()
    except (ValueError, TimeoutError):
        await telephony.aclose()
        return
    components, degraded = await build_session_components(state)
    await telephony.send_json(
        {
            "type": "ready",
            "call_id": info.call_id,
            "frame_ms": 20,
            "sample_rate": 16000,
            "degraded": degraded,
        }
    )
    pending: set[asyncio.Task[None]] = set()

    def forward(event: CallEvent) -> None:
        payload = _frame_for(event)
        if payload is None:
            return
        task = asyncio.create_task(telephony.send_json(payload))
        pending.add(task)
        task.add_done_callback(pending.discard)

    try:
        await state.agent.run_call(
            telephony,
            stt=components.stt,
            tts=components.tts,
            vad=components.vad,
            on_event=forward,
        )
    except WebSocketDisconnect:
        pass
    except Exception as error:
        await telephony.send_error("call_failed", str(error))
    finally:
        for task in pending:
            task.cancel()
        await telephony.aclose()


def _frame_for(event: CallEvent) -> dict[str, object] | None:
    kind = str(getattr(event, "type", ""))
    data = dict(getattr(event, "data", {}) or {})
    if kind == "call.state":
        return {"type": "state", "value": str(data.get("value", ""))}
    if kind == "transcript.turn" and data.get("text"):
        return {
            "type": "transcript",
            "role": str(data.get("role", "agent")),
            "text": str(data.get("text", "")),
            "final": True,
            "turn": int(data.get("turn", 0) or 0),
        }
    if kind == "latency.turn":
        return {
            "type": "latency",
            "turn": int(data.get("turn", 0) or 0),
            "endpoint_ms": int(data.get("endpoint_ms", 0) or 0),
            "stt_ms": int(data.get("stt_ms", 0) or 0),
            "llm_first_token_ms": int(data.get("llm_first_token_ms", 0) or 0),
            "llm_total_ms": int(data.get("llm_total_ms", 0) or 0),
            "tts_first_chunk_ms": int(data.get("tts_first_chunk_ms", 0) or 0),
            "first_audio_ms": int(data.get("first_audio_ms", 0) or 0),
        }
    return None


__all__ = ["router"]
