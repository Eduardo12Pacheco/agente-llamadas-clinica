"""AMI client tests against an in-process fake Asterisk manager (T15)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path

from clinic_voice_agent.adapters.telephony.ami import AmiClient

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "ami"
HANDSHAKE_UUID = "40325ec2-5efd-4bd3-805f-53576e581d13"


def _fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


async def _read_action(reader: asyncio.StreamReader) -> dict[str, str] | None:
    fields: dict[str, str] = {}
    while True:
        line = await reader.readline()
        if not line:
            return fields or None
        text = line.decode().strip()
        if not text:
            if fields:
                return fields
            continue
        key, _, value = text.partition(":")
        fields[key.strip()] = value.strip()


class FakeAmi:
    """Minimal AMI server replaying the committed fixture messages."""

    def __init__(
        self,
        *,
        login_ok: bool = True,
        redirect_ok: bool = True,
        on_action: Callable[[dict[str, str]], None] | None = None,
    ) -> None:
        self.login_ok = login_ok
        self.redirect_ok = redirect_ok
        self.on_action = on_action
        self.server: asyncio.AbstractServer | None = None
        self.port = 0
        self.requests: list[dict[str, str]] = []

    async def __aenter__(self) -> FakeAmi:
        self.server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        assert self.server.sockets
        self.port = int(self.server.sockets[0].getsockname()[1])
        return self

    async def __aexit__(self, *exc: object) -> None:
        assert self.server is not None
        self.server.close()
        await self.server.wait_closed()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            writer.write(_fixture("banner.txt"))
            await writer.drain()
            while True:
                action = await _read_action(reader)
                if action is None:
                    break
                self.requests.append(action)
                if self.on_action is not None:
                    self.on_action(action)
                name = action.get("Action", "")
                if name == "Login":
                    payload = _fixture(
                        "login_success.txt" if self.login_ok else "login_failure.txt"
                    )
                elif name == "CoreShowChannels":
                    payload = _fixture("core_show_channels.txt")
                elif name == "Redirect":
                    payload = _fixture(
                        "redirect_success.txt" if self.redirect_ok else "redirect_error.txt"
                    )
                elif name == "PJSIPShowEndpoints":
                    payload = _fixture("endpoints.txt")
                else:
                    payload = _fixture("redirect_error.txt")
                writer.write(payload)
                await writer.drain()
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            writer.close()


def _client(port: int) -> AmiClient:
    return AmiClient("127.0.0.1", port, "clinic", "secret", timeout_s=2.0)


async def test_login_success_and_failure() -> None:
    async with FakeAmi() as ami:
        result = await _client(ami.port).login()
        assert result.ok is True
        assert result.message == "Authentication accepted"
    async with FakeAmi(login_ok=False) as ami:
        result = await _client(ami.port).login()
        assert result.ok is False
        assert "failed" in result.detail.lower()


async def test_find_channel_matches_audiosocket_uuid() -> None:
    async with FakeAmi() as ami:
        found = await _client(ami.port).find_channel(HANDSHAKE_UUID)
    assert found is not None
    assert found.channel == "PJSIP/100-00000001"
    assert found.caller_id == "100"
    assert found.application_data == HANDSHAKE_UUID


async def test_find_channel_returns_none_for_unknown_uuid() -> None:
    async with FakeAmi() as ami:
        assert await _client(ami.port).find_channel("00000000-0000-0000-0000-000000000000") is None


async def test_redirect_uses_the_found_channel() -> None:
    requests: list[dict[str, str]] = []
    async with FakeAmi(on_action=requests.append) as ami:
        result = await _client(ami.port).redirect(HANDSHAKE_UUID, 300)
    assert result.ok is True
    redirects = [item for item in requests if item.get("Action") == "Redirect"]
    assert redirects
    assert redirects[0]["Channel"] == "PJSIP/100-00000001"
    assert redirects[0]["Exten"] == "300"
    assert redirects[0]["Context"] == "clinic"


async def test_redirect_failure_is_returned_not_raised() -> None:
    async with FakeAmi(redirect_ok=False) as ami:
        result = await _client(ami.port).redirect(HANDSHAKE_UUID, 300)
    assert result.ok is False
    assert "no such channel" in result.detail.lower()


async def test_redirect_with_unknown_channel_does_not_send_redirect() -> None:
    requests: list[dict[str, str]] = []
    async with FakeAmi(on_action=requests.append) as ami:
        result = await _client(ami.port).redirect("00000000-0000-0000-0000-000000000000", 300)
    assert result.ok is False
    assert not [item for item in requests if item.get("Action") == "Redirect"]


async def test_status_reports_endpoints() -> None:
    async with FakeAmi() as ami:
        status = await _client(ami.port).status()
    assert status.ok is True
    assert status.endpoints == {"100": "online", "300": "offline"}


async def test_network_errors_never_raise() -> None:
    client = AmiClient("127.0.0.1", 1, "clinic", "secret", timeout_s=0.2)
    login = await client.login()
    assert login.ok is False
    assert login.detail
    redirect = await client.redirect(HANDSHAKE_UUID, 300)
    assert redirect.ok is False
    status = await client.status()
    assert status.ok is False


async def test_timeout_never_raises() -> None:
    async def silent(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await asyncio.sleep(5)
        writer.close()

    server = await asyncio.start_server(silent, "127.0.0.1", 0)
    assert server.sockets
    port = int(server.sockets[0].getsockname()[1])
    try:
        result = await AmiClient("127.0.0.1", port, "clinic", "s", timeout_s=0.2).login()
    finally:
        server.close()
        await server.wait_closed()
    assert result.ok is False
    assert "timeout" in result.detail.lower()
