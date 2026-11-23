"""Browser WebSocket telephony adapter (D13, S31, T14)."""

from __future__ import annotations

import asyncio
import contextlib
import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

from starlette.websockets import WebSocket, WebSocketDisconnect

from clinic_voice_agent.domain.clock import Clock
from clinic_voice_agent.domain.models import (
    AudioIn,
    CallInfo,
    ChannelKind,
    DtmfIn,
    HangupIn,
    InboundEvent,
    TextIn,
)

FRAME_BYTES = 640
VALID_DTMF = frozenset("0123456789*#")
START_TIMEOUT_S = 10.0


class BrowserWsTelephony:
    """One browser call over ``/api/v1/ws/call`` (D13).

    The first client message must be ``{"type": "start"}``; binary frames are
    PCM16LE mono 16 kHz in exactly 320-sample chunks and JSON control messages
    carry DTMF, mute, hangup and the text fallback.
    """

    channel = ChannelKind.BROWSER
    wire_sample_rate = 16000
    supports_dtmf = True

    def __init__(self, websocket: WebSocket, clock: Clock) -> None:
        self._websocket = websocket
        self._clock = clock
        self._send_lock = asyncio.Lock()
        self._closed = False
        self._muted = False
        self._started = False
        self._info: CallInfo | None = None
        self._start_payload: dict[str, Any] = {}

    async def start(self) -> CallInfo:
        """Wait for the D13 ``start`` frame and return the call identity."""
        if self._info is not None:
            return self._info
        message = await asyncio.wait_for(self._websocket.receive(), START_TIMEOUT_S)
        text = message.get("text")
        if text is None:
            await self.send_error("start_required", "first message must be a start JSON frame")
            raise ValueError("browser call must start with a JSON start message")
        try:
            payload = json.loads(text)
        except ValueError as error:
            await self.send_error("invalid_start", "start message is not valid JSON")
            raise ValueError("invalid start message") from error
        if not isinstance(payload, dict) or payload.get("type") != "start":
            await self.send_error("start_required", "first message must be a start JSON frame")
            raise ValueError("browser call must start with a JSON start message")
        self._start_payload = payload
        self._started = True
        self._info = CallInfo(
            call_id=str(uuid.uuid4()),
            channel=self.channel,
            caller_label=str(payload.get("input_label") or "browser"),
            started_at=self._clock.now(),
        )
        return self._info

    @property
    def start_payload(self) -> dict[str, Any]:
        """The parsed start frame (scenario, input label)."""
        return self._start_payload

    @property
    def muted(self) -> bool:
        """Whether the caller muted the microphone."""
        return self._muted

    async def inbound(self) -> AsyncIterator[InboundEvent]:
        """Yield audio, DTMF, text and hangup events from the socket."""
        if not self._started:
            raise RuntimeError("start() must be awaited before inbound()")
        while True:
            try:
                message = await self._websocket.receive()
            except WebSocketDisconnect:
                yield HangupIn(reason="hangup")
                return
            if message.get("type") == "websocket.disconnect":
                yield HangupIn(reason="hangup")
                return
            body = message.get("bytes")
            if body is not None:
                if len(body) != FRAME_BYTES:
                    await self.send_error(
                        "invalid_audio_frame",
                        f"expected {FRAME_BYTES} bytes, received {len(body)}",
                    )
                    continue
                if not self._muted:
                    yield AudioIn(pcm16=body)
                continue
            text = message.get("text")
            if text is None:
                continue
            event = await self._control(text)
            if event is None:
                continue
            yield event
            if isinstance(event, HangupIn):
                return

    async def _control(self, text: str) -> InboundEvent | None:
        try:
            payload = json.loads(text)
        except ValueError:
            await self.send_error("invalid_message", "message is not valid JSON")
            return None
        if not isinstance(payload, dict):
            await self.send_error("invalid_message", "message must be an object")
            return None
        kind = payload.get("type")
        if kind == "dtmf":
            digit = str(payload.get("digit", ""))
            if digit not in VALID_DTMF:
                await self.send_error("invalid_dtmf", "digit must be 0-9, * or #")
                return None
            return DtmfIn(digit=digit)
        if kind == "mute":
            self._muted = bool(payload.get("muted"))
            return None
        if kind == "hangup":
            return HangupIn(reason="hangup")
        if kind == "text":
            body = str(payload.get("text", "")).strip()
            if not body:
                await self.send_error("empty_text", "text fallback cannot be empty")
                return None
            return TextIn(text=body)
        if kind == "start":
            return None
        await self.send_error("unsupported_message", f"unsupported message type: {kind}")
        return None

    async def send_json(self, payload: dict[str, Any]) -> None:
        """Send one JSON event unless the socket is already closed."""
        if self._closed:
            return
        async with self._send_lock:
            with contextlib.suppress(WebSocketDisconnect, RuntimeError):
                await self._websocket.send_json(payload)

    async def send_audio(self, frame_pcm16: bytes) -> None:
        """Send one 20 ms PCM16 frame."""
        if self._closed:
            return
        async with self._send_lock:
            with contextlib.suppress(WebSocketDisconnect, RuntimeError):
                await self._websocket.send_bytes(frame_pcm16)

    async def clear_playback(self) -> None:
        """Tell the client to drop every scheduled audio source."""
        await self.send_json({"type": "playback.clear"})

    async def send_error(self, code: str, message: str) -> None:
        """Send a typed protocol error."""
        await self.send_json({"type": "error", "code": code, "message": message})

    async def transfer(self, target: str) -> bool:
        """The browser simulator has no human leg; end with a handoff notice."""
        del target
        await self.send_json({"type": "ended", "reason": "handoff"})
        return False

    async def hangup(self, reason: str) -> None:
        """Tell the browser the call ended."""
        await self.send_json({"type": "ended", "reason": reason})

    async def aclose(self) -> None:
        """Close the underlying WebSocket once."""
        if self._closed:
            return
        self._closed = True
        with contextlib.suppress(WebSocketDisconnect, RuntimeError):
            await self._websocket.close()


__all__ = ["FRAME_BYTES", "BrowserWsTelephony"]
