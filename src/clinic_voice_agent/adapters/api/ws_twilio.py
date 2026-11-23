"""``/api/v1/ws/twilio/{token}``: Twilio Media Streams call (S34, D15, T16)."""

from __future__ import annotations

import hmac
import os

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from starlette.websockets import WebSocket, WebSocketDisconnect

from clinic_voice_agent.adapters.api.deps import STATE_ATTR, AppState
from clinic_voice_agent.adapters.api.voice import build_session_components
from clinic_voice_agent.adapters.telephony.twilio_media import (
    TwilioMediaTelephony,
    validate_signature,
)
from clinic_voice_agent.config import Settings

router = APIRouter(tags=["realtime"])

SIGNATURE_HEADER = "x-twilio-signature"
AUTH_TOKEN_ENV = "TWILIO_AUTH_TOKEN"  # noqa: S105 - environment variable name, not a value


def _state(websocket: WebSocket) -> AppState:
    return getattr(websocket.app.state, STATE_ATTR)  # type: ignore[no-any-return]


def expected_stream_token(state: AppState) -> str | None:
    """Resolve the shared path token from settings or the 0600 secret file."""
    if state.settings.twilio_stream_token is not None:
        return state.settings.twilio_stream_token.get_secret_value()
    if state.secret_store is not None:
        return state.secret_store.get("twilio_stream_token")  # type: ignore[no-any-return]
    return None


def signature_url(websocket: WebSocket, settings: Settings) -> str:
    """Return the signed public URL (configuration wins over the request host)."""
    if settings.twilio_public_url:
        return settings.twilio_public_url
    host = websocket.headers.get("host", "")
    return f"wss://{host}{websocket.url.path}"


def signature_is_valid(websocket: WebSocket, settings: Settings) -> bool:
    """Validate ``X-Twilio-Signature`` when both the header and token are present."""
    signature = websocket.headers.get(SIGNATURE_HEADER)
    auth_token = os.environ.get(AUTH_TOKEN_ENV)
    if not signature or not auth_token:
        return True
    return validate_signature(auth_token, signature_url(websocket, settings), {}, signature)


async def _deny(websocket: WebSocket, status_code: int, detail: str) -> None:
    """Reject the upgrade with an HTTP status before accepting the socket."""
    try:
        await websocket.send_denial_response(
            JSONResponse({"detail": detail}, status_code=status_code)
        )
    except Exception:  # pragma: no cover - servers without the denial extension
        await websocket.close(code=1008)


@router.websocket("/ws/twilio/{token}")
async def ws_twilio(websocket: WebSocket, token: str) -> None:
    """Authenticate the path token/signature and run one Twilio call."""
    state = _state(websocket)
    expected = expected_stream_token(state)
    enabled = state.settings.twilio_enabled
    token_ok = bool(expected) and hmac.compare_digest(token, expected or "")
    if not enabled or not token_ok:
        await _deny(websocket, 404, "twilio stream not available")
        return
    if not signature_is_valid(websocket, state.settings):
        await _deny(websocket, 404, "invalid twilio signature")
        return
    await websocket.accept()
    telephony = TwilioMediaTelephony(
        websocket,
        clock=state.clock,
        stream_token=expected or "",
    )
    try:
        await telephony.start()
        components, _degraded = await build_session_components(state)
        await state.agent.run_call(
            telephony,
            stt=components.stt,
            tts=components.tts,
            vad=components.vad,
        )
    except (ValueError, TimeoutError):
        pass
    except WebSocketDisconnect:
        pass
    except Exception as error:
        await telephony.send_error(str(error))
    finally:
        await telephony.aclose()


__all__ = [
    "expected_stream_token",
    "router",
    "signature_is_valid",
    "signature_url",
]
