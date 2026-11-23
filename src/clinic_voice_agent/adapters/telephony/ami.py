"""Minimal asyncio Asterisk Manager Interface client (D14, T15).

The client only implements what the SIP channel needs: authentication,
channel lookup by AudioSocket UUID, a ``Redirect`` to the human extension and a
small endpoint status probe. It never raises on network errors: every method
returns a typed result with ``ok=False`` and a human-readable ``detail`` so the
operator UI and ``clinic-voice sip status`` can degrade gracefully.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field

DEFAULT_TIMEOUT_S = 3.0
MAX_EVENTS = 500
ActionHandler = Callable[[asyncio.StreamReader, asyncio.StreamWriter], Awaitable["AmiResponse"]]
ONLINE_STATES = frozenset(
    {
        "Not in use",
        "In use",
        "Busy",
        "Ringing",
        "Ring",
        "InUse",
        "Idle",
        "Unknown",
    }
)


@dataclass(frozen=True, slots=True)
class AmiResponse:
    """One AMI action result plus any events it produced."""

    ok: bool
    message: str = ""
    fields: Mapping[str, str] = field(default_factory=dict)
    events: tuple[Mapping[str, str], ...] = ()
    detail: str = ""


@dataclass(frozen=True, slots=True)
class AmiChannel:
    """The Asterisk channel that owns one AudioSocket call."""

    channel: str
    caller_id: str = "SIP"
    application: str = "AudioSocket"
    application_data: str = ""


@dataclass(frozen=True, slots=True)
class AmiStatus:
    """Login and PJSIP endpoint status used by ``GET /api/v1/sip/status``."""

    ok: bool
    endpoints: Mapping[str, str] = field(default_factory=dict)
    detail: str = ""


def _encode_action(fields: Mapping[str, str]) -> bytes:
    lines = "".join(f"{name}: {value}\r\n" for name, value in fields.items())
    return (lines + "\r\n").encode("utf-8")


async def _read_message(reader: asyncio.StreamReader) -> dict[str, str] | None:
    """Read one ``Key: Value`` block; ``None`` on EOF before any field."""
    message: dict[str, str] = {}
    while True:
        line = await reader.readline()
        if not line:
            return message or None
        text = line.decode("utf-8", "replace").rstrip("\r\n")
        if not text:
            if message:
                return message
            continue
        if ":" in text:
            key, value = text.split(":", 1)
            message[key.strip()] = value.strip()
    # pragma: no cover - the loop only exits through the returns above


class AmiClient:
    """One-shot AMI sessions with bounded timeouts (T15)."""

    def __init__(
        self,
        host: str,
        port: int,
        user: str,
        secret: str,
        *,
        timeout_s: float = DEFAULT_TIMEOUT_S,
    ) -> None:
        self._host = host
        self._port = port
        self._user = user
        self._secret = secret
        self._timeout_s = timeout_s

    async def login(self) -> AmiResponse:
        """Open one connection and authenticate."""
        return await self._run(self._login)

    async def find_channel(self, uuid: str) -> AmiChannel | None:
        """Return the AudioSocket channel whose application data starts with ``uuid``."""
        response = await self._collect(
            {"Action": "CoreShowChannels"},
            complete_event="CoreShowChannelsComplete",
        )
        if not response.ok:
            return None
        for event in response.events:
            if event.get("Event") != "CoreShowChannel":
                continue
            if event.get("Application") != "AudioSocket":
                continue
            if not str(event.get("ApplicationData", "")).startswith(uuid):
                continue
            channel = str(event.get("Channel", ""))
            if not channel:
                continue
            return AmiChannel(
                channel=channel,
                caller_id=str(event.get("CallerIDNum") or "SIP"),
                application=str(event.get("Application", "AudioSocket")),
                application_data=str(event.get("ApplicationData", "")),
            )
        return None

    async def redirect(
        self, uuid: str, extension: int | str, context: str = "clinic"
    ) -> AmiResponse:
        """Redirect the channel of ``uuid`` to a dialplan extension."""
        found = await self.find_channel(uuid)
        if found is None:
            return AmiResponse(ok=False, detail="channel not found", message="channel not found")
        response = await self._run(
            lambda reader, writer: self._single_action(
                reader,
                writer,
                {
                    "Action": "Redirect",
                    "Channel": found.channel,
                    "Context": context,
                    "Exten": str(extension),
                    "Priority": "1",
                },
            )
        )
        return response

    async def status(self) -> AmiStatus:
        """Login and summarise the state of the configured softphone endpoints."""
        response = await self._collect(
            {"Action": "PJSIPShowEndpoints"},
            complete_event="EndpointListComplete",
        )
        if not response.ok:
            return AmiStatus(ok=False, detail=response.detail or response.message)
        endpoints: dict[str, str] = {"100": "offline", "300": "offline"}
        for event in response.events:
            if event.get("Event") != "EndpointList":
                continue
            name = str(event.get("ObjectName", ""))
            if name not in endpoints:
                continue
            state = str(event.get("DeviceState", "")).strip()
            endpoints[name] = "online" if state in ONLINE_STATES else "offline"
        return AmiStatus(ok=True, endpoints=endpoints)

    # -- transport --------------------------------------------------------
    async def _run(self, action: ActionHandler) -> AmiResponse:
        try:
            return await asyncio.wait_for(self._session(action), self._timeout_s)
        except (TimeoutError, OSError, ValueError, asyncio.IncompleteReadError) as error:
            return AmiResponse(ok=False, detail=f"{type(error).__name__}: {error}")

    async def _session(self, action: ActionHandler) -> AmiResponse:
        reader, writer = await asyncio.open_connection(self._host, self._port)
        try:
            await reader.readline()  # AMI banner
            login = await self._login(reader, writer)
            if not login.ok:
                return login
            return await action(reader, writer)
        finally:
            writer.close()
            with contextlib.suppress(OSError):
                await writer.wait_closed()

    async def _login(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> AmiResponse:
        return await self._single_action(
            reader,
            writer,
            {
                "Action": "Login",
                "Username": self._user,
                "Secret": self._secret,
                "Events": "off",
            },
        )

    async def _single_action(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        fields: Mapping[str, str],
    ) -> AmiResponse:
        writer.write(_encode_action(fields))
        await writer.drain()
        message = await _read_message(reader)
        if message is None:
            return AmiResponse(ok=False, detail="connection closed")
        ok = message.get("Response", "") == "Success"
        return AmiResponse(
            ok=ok,
            message=message.get("Message", ""),
            fields=message,
            detail="" if ok else message.get("Message", "authentication or action failed"),
        )

    async def _collect(self, fields: Mapping[str, str], *, complete_event: str) -> AmiResponse:
        return await self._run(
            lambda reader, writer: self._collect_action(reader, writer, fields, complete_event)
        )

    async def _collect_action(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        fields: Mapping[str, str],
        complete_event: str,
    ) -> AmiResponse:
        writer.write(_encode_action(fields))
        await writer.drain()
        first = await _read_message(reader)
        if first is None:
            return AmiResponse(ok=False, detail="connection closed")
        if first.get("Response", "") != "Success":
            return AmiResponse(
                ok=False,
                message=first.get("Message", ""),
                fields=first,
                detail=first.get("Message", "AMI action failed"),
            )
        events: list[Mapping[str, str]] = []
        for _ in range(MAX_EVENTS):
            message = await _read_message(reader)
            if message is None:
                break
            events.append(message)
            if message.get("Event") == complete_event:
                break
        return AmiResponse(
            ok=True,
            message=first.get("Message", ""),
            fields=first,
            events=tuple(events),
        )


__all__ = ["AmiChannel", "AmiClient", "AmiResponse", "AmiStatus"]
