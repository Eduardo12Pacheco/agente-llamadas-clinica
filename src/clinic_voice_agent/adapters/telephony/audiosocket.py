"""Asterisk AudioSocket codec, telephony adapter and TCP server (D14, S32, T15).

Protocol (https://docs.asterisk.org/Configuration/Channel-Drivers/AudioSocket/):
each frame is ``1 byte kind + 2 bytes big-endian payload length + payload``.
The first frame of a call is the 16-byte binary UUID (kind ``0x01``), followed
by 8 kHz signed-linear PCM (kind ``0x10``), DTMF digits (``0x03``) and a
terminator (``0x00``). The adapter exposes the same ``TelephonyPort`` as every
other channel and is exercised by the shared contract suite.
"""

from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import struct
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import structlog

from clinic_voice_agent.adapters.telephony.ami import AmiClient
from clinic_voice_agent.application.ports import AuditLogPort
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.audio.framing import FrameAssembler
from clinic_voice_agent.domain.audio.resample import resample_pcm16
from clinic_voice_agent.domain.clock import Clock, SystemClock
from clinic_voice_agent.domain.models import (
    AudioIn,
    CallInfo,
    ChannelKind,
    DtmfIn,
    HangupIn,
    InboundEvent,
)

KIND_TERMINATE = 0x00
KIND_UUID = 0x01
KIND_DTMF = 0x03
KIND_SLIN_8K = 0x10
KIND_SLIN_16K = 0x12
KIND_ERROR = 0xFF

MAX_PAYLOAD_BYTES = 4096
HEADER_BYTES = 3
MAX_KIND = 0xFF
WIRE_RATE = 8000
FRAME_MS = 20
FRAME_BYTES_8K = 320
FRAME_BYTES_16K = 640
UUID_BYTES = 16
HANDSHAKE_TIMEOUT_S = 5.0
VALID_DTMF = frozenset("0123456789*#")

logger = structlog.get_logger(__name__)


class FrameError(ValueError):
    """Raised when an AudioSocket frame header or payload is invalid."""


def encode_frame(kind: int, payload: bytes = b"") -> bytes:
    """Encode one AudioSocket frame (``>BH`` header + payload)."""
    if not 0 <= kind <= MAX_KIND:
        raise FrameError("frame kind must fit in one byte")
    if len(payload) > MAX_PAYLOAD_BYTES:
        raise FrameError(f"payload exceeds {MAX_PAYLOAD_BYTES} bytes")
    return struct.pack(">BH", kind, len(payload)) + payload


class FrameDecoder:
    """Incremental decoder: ``feed`` arbitrary chunks, get complete frames."""

    def __init__(self) -> None:
        self._buffer = bytearray()

    @property
    def buffered_bytes(self) -> int:
        return len(self._buffer)

    def feed(self, data: bytes) -> list[tuple[int, bytes]]:
        """Append bytes and return every complete ``(kind, payload)`` frame."""
        self._buffer.extend(data)
        frames: list[tuple[int, bytes]] = []
        while len(self._buffer) >= HEADER_BYTES:
            kind, length = struct.unpack(">BH", self._buffer[:HEADER_BYTES])
            if length > MAX_PAYLOAD_BYTES:
                raise FrameError(f"payload length {length} exceeds {MAX_PAYLOAD_BYTES}")
            total = 3 + length
            if len(self._buffer) < total:
                break
            payload = bytes(self._buffer[3:total])
            del self._buffer[:total]
            frames.append((kind, payload))
        return frames


@dataclass(frozen=True, slots=True)
class Handshake:
    """The parsed first frame of an AudioSocket call."""

    call_id: str


def parse_handshake(kind: int, payload: bytes) -> Handshake:
    """Validate the UUID handshake frame and return the call id."""
    if kind != KIND_UUID:
        raise FrameError(f"expected UUID frame 0x01, received 0x{kind:02x}")
    if len(payload) != UUID_BYTES:
        raise FrameError(f"UUID frame must carry {UUID_BYTES} bytes")
    try:
        return Handshake(call_id=str(uuid.UUID(bytes=payload)))
    except ValueError as error:
        raise FrameError("invalid UUID in handshake") from error


class AudioSocketTelephony:
    """One Asterisk call over an AudioSocket TCP connection (D14)."""

    channel = ChannelKind.SIP
    wire_sample_rate = WIRE_RATE
    supports_dtmf = True

    def __init__(  # noqa: PLR0913 - transport wiring options
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        *,
        call_id: str,
        clock: Clock | None = None,
        ami: AmiClient | None = None,
        caller_label: str = "SIP",
        channel_name: str | None = None,
        audit: AuditLogPort | None = None,
    ) -> None:
        self._reader = reader
        self._writer = writer
        self._call_id = call_id
        self._clock = clock or SystemClock()
        self._ami = ami
        self._caller_label = caller_label
        self._channel_name = channel_name
        self._audit = audit
        self._info: CallInfo | None = None
        self._closed = False
        self._started = False
        self.cleared = 0
        self.sent_frames = 0
        self.hangup_reason: str | None = None

    @property
    def call_id(self) -> str:
        return self._call_id

    async def start(self) -> CallInfo:
        """Return the call identity (the UUID arrived in the handshake frame)."""
        if self._info is not None:
            return self._info
        self._started = True
        self._info = CallInfo(
            call_id=self._call_id,
            channel=self.channel,
            caller_label=self._caller_label,
            started_at=self._clock.now(),
        )
        return self._info

    def inbound(self) -> AsyncIterator[InboundEvent]:
        """Yield audio, DTMF and hangup events decoded from the socket."""
        return self._iterate()

    async def _iterate(self) -> AsyncIterator[InboundEvent]:  # noqa: PLR0912 - protocol dispatch
        if not self._started:
            await self.start()
        if self._closed:
            yield HangupIn(reason=self.hangup_reason or "hangup")
            return
        decoder = FrameDecoder()
        assembler_8k = FrameAssembler(FRAME_BYTES_8K)
        assembler_16k = FrameAssembler(FRAME_BYTES_16K)
        while not self._closed:
            try:
                chunk = await self._reader.read(MAX_PAYLOAD_BYTES)
            except (ConnectionError, OSError):
                yield HangupIn(reason="hangup")
                return
            if not chunk:
                yield HangupIn(reason="hangup")
                return
            try:
                frames = decoder.feed(chunk)
            except FrameError:
                yield HangupIn(reason="error")
                return
            for kind, payload in frames:
                if kind == KIND_SLIN_8K:
                    for frame in assembler_8k.push(payload):
                        yield AudioIn(pcm16=frame)
                elif kind == KIND_SLIN_16K:
                    for frame16 in assembler_16k.push(payload):
                        yield AudioIn(pcm16=resample_pcm16(frame16, 16000, WIRE_RATE))
                elif kind == KIND_DTMF:
                    digit = payload.decode("ascii", "ignore")
                    if digit in VALID_DTMF:
                        yield DtmfIn(digit=digit)
                elif kind == KIND_TERMINATE:
                    self.hangup_reason = "hangup"
                    yield HangupIn(reason="hangup")
                    return
                elif kind == KIND_ERROR:
                    self.hangup_reason = "error"
                    yield HangupIn(reason="error")
                    return
                # Unknown/supported-but-unused kinds are ignored on purpose.

    async def send_audio(self, frame_pcm16: bytes) -> None:
        """Send exactly one 20 ms 8 kHz PCM16 frame."""
        if len(frame_pcm16) != FRAME_BYTES_8K:
            raise ValueError(f"AudioSocket frames must be {FRAME_BYTES_8K} bytes")
        if self._closed:
            return
        with contextlib.suppress(ConnectionError, OSError):
            self._writer.write(encode_frame(KIND_SLIN_8K, frame_pcm16))
            await self._writer.drain()
        self.sent_frames += 1

    async def clear_playback(self) -> None:
        """Count the local buffer drop; the wire protocol has no clear message."""
        self.cleared += 1

    async def transfer(self, target: str) -> bool:
        """Redirect the call to the human extension through AMI."""
        if self._ami is None:
            return False
        result = await self._ami.redirect(self._call_id, target)
        if result.ok and self._audit is not None:
            self._audit.append(
                event="sip.transfer",
                actor="agent",
                call_id=self._call_id,
                payload={"target": str(target)},
            )
        return result.ok

    async def hangup(self, reason: str) -> None:
        """Send the terminator frame and close the socket once."""
        self.hangup_reason = reason
        if self._closed:
            return
        self._closed = True
        with contextlib.suppress(ConnectionError, OSError):
            self._writer.write(encode_frame(KIND_TERMINATE))
            await self._writer.drain()
        with contextlib.suppress(ConnectionError, OSError):
            self._writer.close()
            await self._writer.wait_closed()

    async def aclose(self) -> None:
        """Close the socket idempotently."""
        if self._closed:
            return
        self._closed = True
        with contextlib.suppress(ConnectionError, OSError):
            self._writer.close()
            await self._writer.wait_closed()


SessionFactory = Callable[[AudioSocketTelephony], Awaitable[Any]]


class AudioSocketServer:
    """Accept AudioSocket connections from Asterisk and run one call each."""

    def __init__(  # noqa: PLR0913 - server wiring options
        self,
        settings: Settings,
        session_factory: SessionFactory,
        *,
        audit: AuditLogPort | None = None,
        clock: Clock | None = None,
        ami: AmiClient | None = None,
        host: str | None = None,
        port: int | None = None,
        handshake_timeout_s: float = HANDSHAKE_TIMEOUT_S,
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._audit = audit
        self._clock = clock or SystemClock()
        self._ami = ami
        self._host = settings.audiosocket_host if host is None else host
        self._requested_port = settings.audiosocket_port if port is None else port
        self._handshake_timeout_s = handshake_timeout_s
        self._networks = _parse_networks(settings.audiosocket_allow)
        self._server: asyncio.AbstractServer | None = None
        self._port = 0
        self._sessions: set[asyncio.Task[Any]] = set()

    @property
    def port(self) -> int:
        return self._port

    @property
    def listening(self) -> bool:
        return self._server is not None and self._server.is_serving()

    @property
    def active_connections(self) -> int:
        return len(self._sessions)

    async def start(self) -> int:
        """Bind the listener and return the actual port (supports port 0)."""
        if self._server is not None:
            return self._port
        self._server = await asyncio.start_server(self._handle, self._host, self._requested_port)
        sockets = self._server.sockets or ()
        if sockets:
            self._port = int(sockets[0].getsockname()[1])
        else:  # pragma: no cover - a listening server always has a socket
            self._port = self._requested_port
        logger.info("sip.listener.started", host=self._host, port=self._port)
        return self._port

    async def aclose(self) -> None:
        """Stop accepting connections and wait for the in-flight calls."""
        server, self._server = self._server, None
        if server is not None:
            server.close()
            with contextlib.suppress(Exception):
                await server.wait_closed()
        for task in list(self._sessions):
            task.cancel()
        if self._sessions:
            await asyncio.gather(*self._sessions, return_exceptions=True)
        self._sessions.clear()
        logger.info("sip.listener.stopped", port=self._port)

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = writer.get_extra_info("peername")
        peer_ip = str(peer[0]) if isinstance(peer, tuple) and peer else ""
        if not self._peer_allowed(peer_ip):
            self._audit_event("sip.peer_rejected", None, {"peer": peer_ip})
            logger.warning("sip.peer.rejected", peer=peer_ip)
            _close(writer)
            return
        try:
            handshake = await asyncio.wait_for(
                self._read_handshake(reader), self._handshake_timeout_s
            )
        except (TimeoutError, asyncio.IncompleteReadError, FrameError, ValueError):
            _close(writer)
            return
        caller_label = "SIP"
        channel_name: str | None = None
        if self._ami is not None:
            with contextlib.suppress(Exception):
                found = await self._ami.find_channel(handshake.call_id)
                if found is not None:
                    caller_label = found.caller_id or "SIP"
                    channel_name = found.channel
        telephony = AudioSocketTelephony(
            reader,
            writer,
            call_id=handshake.call_id,
            clock=self._clock,
            ami=self._ami,
            caller_label=caller_label,
            channel_name=channel_name,
            audit=self._audit,
        )
        self._audit_event(
            "sip.call_opened",
            handshake.call_id,
            {"peer": peer_ip, "channel": channel_name or ""},
        )
        task = asyncio.current_task()
        if task is not None:
            self._sessions.add(task)
        try:
            await self._session_factory(telephony)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("sip.call.failed", call_id=handshake.call_id)
        finally:
            await telephony.aclose()
            if task is not None:
                self._sessions.discard(task)

    async def _read_handshake(self, reader: asyncio.StreamReader) -> Handshake:
        header = await reader.readexactly(3)
        kind, length = struct.unpack(">BH", header)
        if length > MAX_PAYLOAD_BYTES:
            raise FrameError(f"payload length {length} exceeds {MAX_PAYLOAD_BYTES}")
        payload = await reader.readexactly(length)
        return parse_handshake(kind, payload)

    def _peer_allowed(self, peer_ip: str) -> bool:
        try:
            address = ipaddress.ip_address(peer_ip)
        except ValueError:
            return False
        return any(address in network for network in self._networks)

    def _audit_event(self, event: str, call_id: str | None, payload: dict[str, Any]) -> None:
        if self._audit is None:
            return
        with contextlib.suppress(Exception):
            self._audit.append(event=event, actor="asterisk", call_id=call_id, payload=payload)


def _parse_networks(value: str) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    for item in value.split(","):
        candidate = item.strip()
        if not candidate:
            continue
        networks.append(ipaddress.ip_network(candidate, strict=False))
    return tuple(networks)


def _close(writer: asyncio.StreamWriter) -> None:
    with contextlib.suppress(ConnectionError, OSError):
        writer.close()


def frame_bytes_for(wire_rate: int, frame_ms: int = FRAME_MS) -> int:
    """Bytes of one PCM16 frame at ``wire_rate`` (helper for tests and callers)."""
    return int(wire_rate * frame_ms / 1000) * 2


__all__ = [
    "MAX_PAYLOAD_BYTES",
    "AudioSocketServer",
    "AudioSocketTelephony",
    "FrameDecoder",
    "FrameError",
    "Handshake",
    "encode_frame",
    "parse_handshake",
]
