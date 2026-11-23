"""Twilio Media Streams telephony adapter (S34, D15, T16).

Twilio sends μ-law 8 kHz mono audio as base64 payloads inside JSON text frames;
this adapter decodes them into 20 ms PCM16 frames for the shared session
pipeline and encodes the agent's frames back the same way. It is tested only
with schema-based fixtures: no Twilio account or network is involved.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import hmac
import json
import uuid
from collections.abc import AsyncIterator, Mapping
from typing import Any, Protocol

import numpy as np

from clinic_voice_agent.domain.audio.framing import FrameAssembler
from clinic_voice_agent.domain.audio.mulaw import mulaw_decode, mulaw_encode
from clinic_voice_agent.domain.clock import Clock
from clinic_voice_agent.domain.models import (
    AudioIn,
    CallInfo,
    ChannelKind,
    DtmfIn,
    HangupIn,
    InboundEvent,
)

WIRE_RATE = 8000
FRAME_SAMPLES = 160  # 20 ms at 8 kHz
FRAME_BYTES = FRAME_SAMPLES * 2
START_TIMEOUT_S = 10.0


class TwilioSocket(Protocol):
    """The subset of a Starlette WebSocket a Twilio stream needs."""

    async def receive(self) -> Mapping[str, Any]: ...

    async def send_text(self, data: str) -> None: ...

    async def close(self) -> None: ...


def compute_signature(auth_token: str, url: str, params: Mapping[str, str] | None = None) -> str:
    """Compute Twilio's ``X-Twilio-Signature``.

    Twilio hashes the full URL followed by every POST parameter name and value
    in case-sensitive alphabetical order, using HMAC-SHA1 and then base64. A
    WebSocket upgrade has no POST body, so ``params`` is empty for media
    streams and the signed payload is the public stream URL.
    """
    payload = url + "".join(f"{key}{value}" for key, value in sorted((params or {}).items()))
    digest = hmac.new(auth_token.encode("utf-8"), payload.encode("utf-8"), hashlib.sha1).digest()
    return base64.b64encode(digest).decode("ascii")


def validate_signature(
    auth_token: str,
    url: str,
    params: Mapping[str, str] | None,
    signature: str,
) -> bool:
    """Constant-time comparison of a received Twilio signature."""
    expected = compute_signature(auth_token, url, params)
    return hmac.compare_digest(expected, signature or "")


class TwilioMediaTelephony:
    """One Twilio bidirectional Media Stream (D15).

    ``start()`` consumes ``connected`` and ``start``, ``inbound()`` yields 8 kHz
    PCM16 frames, DTMF digits and the final hangup, and ``send_audio`` writes
    base64 μ-law ``media`` events. The session calls ``mark_sentence`` after
    each agent sentence so Twilio can report playback progress.
    """

    channel = ChannelKind.TWILIO
    wire_sample_rate = WIRE_RATE
    supports_dtmf = True

    def __init__(
        self,
        websocket: TwilioSocket,
        *,
        clock: Clock,
        stream_token: str = "",
        caller_label: str = "twilio",
        call_id: str | None = None,
    ) -> None:
        self._websocket = websocket
        self._clock = clock
        self._stream_token = stream_token
        self._caller_label = caller_label
        self._fixed_call_id = call_id
        self._stream_sid = ""
        self._call_sid = ""
        self._info: CallInfo | None = None
        self._assembler = FrameAssembler(FRAME_BYTES)
        self._sent_frames: list[bytes] = []
        self._marks: list[int] = []
        self._cleared = 0
        self._closed = False
        self._hangup_reason: str | None = None
        self._started = False

    @property
    def stream_sid(self) -> str:
        return self._stream_sid

    @property
    def sent_frames(self) -> list[bytes]:
        return list(self._sent_frames)

    @property
    def marks(self) -> list[int]:
        return list(self._marks)

    @property
    def cleared(self) -> int:
        return self._cleared

    @property
    def hangup_reason(self) -> str | None:
        return self._hangup_reason

    async def _receive_json(self) -> dict[str, Any] | None:
        message = await self._websocket.receive()
        if message.get("type") == "websocket.disconnect":
            return None
        text = message.get("text")
        if text is None:
            return None
        try:
            payload = json.loads(text)
        except ValueError:
            return None
        return payload if isinstance(payload, dict) else None

    async def start(self) -> CallInfo:
        """Read ``connected``/``start`` and return the call identity."""
        if self._info is not None:
            return self._info
        loop = asyncio.get_running_loop()
        deadline = loop.time() + START_TIMEOUT_S
        while loop.time() < deadline:
            payload = await asyncio.wait_for(self._receive_json(), timeout=START_TIMEOUT_S)
            if payload is None:
                raise ValueError("twilio stream closed before the start event")
            event = payload.get("event")
            if event == "connected":
                continue
            if event == "start":
                start = payload.get("start") or {}
                media_format = start.get("mediaFormat") or {}
                if media_format.get("encoding") not in (None, "audio/x-mulaw"):
                    raise ValueError("twilio media streams must use audio/x-mulaw")
                if int(media_format.get("sampleRate") or WIRE_RATE) != WIRE_RATE:
                    raise ValueError("twilio media streams must use 8000 Hz")
                self._stream_sid = str(start.get("streamSid") or payload.get("streamSid") or "")
                self._call_sid = str(start.get("callSid") or "")
                self._started = True
                self._info = CallInfo(
                    call_id=(
                        self._fixed_call_id
                        or self._call_sid
                        or self._stream_sid
                        or str(uuid.uuid4())
                    ),
                    channel=self.channel,
                    caller_label=self._caller_label,
                    started_at=self._clock.now(),
                )
                return self._info
        raise TimeoutError("twilio start event was not received")

    async def inbound(self) -> AsyncIterator[InboundEvent]:
        """Yield decoded audio, DTMF and the remote hangup."""
        if not self._started:
            raise RuntimeError("start() must be awaited before inbound()")
        while True:
            payload = await self._receive_json()
            if payload is None:
                yield HangupIn(reason=self._hangup_reason or "hangup")
                return
            if not self._same_stream(payload):
                continue
            event = payload.get("event")
            if event == "media":
                media = payload.get("media") or {}
                raw = str(media.get("payload") or "")
                try:
                    encoded = base64.b64decode(raw, validate=False)
                except (ValueError, TypeError):
                    continue
                if not encoded:
                    continue
                pcm = mulaw_decode(encoded).tobytes()
                for frame in self._assembler.push(pcm):
                    yield AudioIn(pcm16=frame)
            elif event == "dtmf":
                digit = str((payload.get("dtmf") or {}).get("digit") or "")
                if len(digit) == 1:
                    yield DtmfIn(digit=digit)
            elif event == "stop":
                yield HangupIn(reason=self._hangup_reason or "hangup")
                return
            elif event in {"connected", "start", "mark"}:
                continue

    def _same_stream(self, payload: Mapping[str, Any]) -> bool:
        """Reject frames that belong to another stream of the same connection."""
        stream_sid = payload.get("streamSid")
        if stream_sid is None or not self._stream_sid:
            return True
        return str(stream_sid) == self._stream_sid

    async def _send(self, payload: Mapping[str, Any]) -> None:
        if self._closed:
            return
        with contextlib.suppress(Exception):
            await self._websocket.send_text(json.dumps(payload, separators=(",", ":")))

    async def send_audio(self, frame_pcm16: bytes) -> None:
        """Encode one 20 ms PCM16 frame as a base64 μ-law ``media`` event."""
        if len(frame_pcm16) != FRAME_BYTES:
            raise ValueError(f"frame must be {FRAME_BYTES} bytes at 8 kHz")
        self._sent_frames.append(frame_pcm16)
        payload = base64.b64encode(mulaw_encode(np.frombuffer(frame_pcm16, dtype=np.int16))).decode(
            "ascii"
        )
        await self._send(
            {"event": "media", "streamSid": self._stream_sid, "media": {"payload": payload}}
        )

    async def send_error(self, message: str) -> None:
        """Send a diagnostic error frame (never contains caller data)."""
        await self._send({"event": "error", "message": message})

    async def mark_sentence(self, index: int) -> None:
        """Ask Twilio to mark the end of one spoken sentence."""
        self._marks.append(index)
        await self._send(
            {
                "event": "mark",
                "streamSid": self._stream_sid,
                "mark": {"name": f"sentence-{index}"},
            }
        )

    async def clear_playback(self) -> None:
        """Tell Twilio to drop buffered outbound audio (barge-in)."""
        self._cleared += 1
        await self._send({"event": "clear", "streamSid": self._stream_sid})

    async def transfer(self, target: str) -> bool:
        """Twilio Media Streams has no transfer leg in this product."""
        del target
        return False

    async def hangup(self, reason: str) -> None:
        """Remember the end reason and close the stream once."""
        self._hangup_reason = reason
        await self.aclose()

    async def aclose(self) -> None:
        """Close the WebSocket once."""
        if self._closed:
            return
        self._closed = True
        with contextlib.suppress(Exception):
            await self._websocket.close()


__all__ = [
    "FRAME_BYTES",
    "TwilioMediaTelephony",
    "TwilioSocket",
    "compute_signature",
    "validate_signature",
]
