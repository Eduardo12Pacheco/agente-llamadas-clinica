"""Docker integration test for the Asterisk SIP/AudioSocket stack (T15).

Runs only with ``-m docker`` (Linux CI + executor). It builds the local
Asterisk image, starts only the ``asterisk`` service with generated secrets,
originates a call through the ``Local/200@clinic`` dialplan, proves that an
AudioSocket connection with a valid UUID arrives and then redirects the call to
extension 300 through AMI. Everything is torn down with ``down -v``.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import socket
import struct
import subprocess
import time
import uuid
from pathlib import Path

import pytest

from clinic_voice_agent.adapters.telephony.ami import AmiClient

REPO = Path(__file__).resolve().parents[2]
COMPOSE = ["docker", "compose", "--profile", "sip"]
ENV = {
    "HOST_LAN_IP": "127.0.0.1",
    "SIP_PASSWORD_100": "sip-test-100",
    "SIP_PASSWORD_300": "sip-test-300",
    "AMI_SECRET": "ami-test-secret",
    "CLINIC_ADMIN_PASSWORD": "test-only",
}
AMI_PORT = 22050


pytestmark = [
    pytest.mark.docker,
    pytest.mark.timeout(1800),
    pytest.mark.skipif(shutil.which("docker") is None, reason="docker is not installed"),
]


def _compose(
    env_file: Path,
    *args: str,
    timeout: float = 120.0,
    override: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    environment = {**os.environ, **ENV}
    command = [*COMPOSE]
    if override is not None:
        command += ["-f", str(REPO / "compose.yaml"), "-f", str(override)]
    command += ["--env-file", str(env_file), *args]
    return subprocess.run(  # noqa: S603 - fixed argv built from constants
        command,
        cwd=REPO,
        env=environment,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _wait_healthy(env_file: Path, *, override: Path, deadline_s: float = 120.0) -> None:
    deadline = time.monotonic() + deadline_s
    while time.monotonic() < deadline:
        result = _compose(env_file, "exec", "-T", "asterisk", "asterisk", "-rx", "core show uptime")
        if result.returncode == 0 and "System uptime" in result.stdout:
            return
        time.sleep(2)
    logs = _compose(env_file, "logs", "--tail", "40", "asterisk", override=override)
    raise AssertionError(f"Asterisk did not become healthy:\n{logs.stdout}\n{logs.stderr}")


def _rx(env_file: Path, command: str, override: Path) -> str:
    result = _compose(
        env_file, "exec", "-T", "asterisk", "asterisk", "-rx", command, override=override
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


async def _read_message(reader: asyncio.StreamReader) -> dict[str, str] | None:
    message: dict[str, str] = {}
    while True:
        line = await reader.readline()
        if not line:
            return message or None
        text = line.decode().strip()
        if not text:
            return message
        key, _, value = text.partition(":")
        message[key.strip()] = value.strip()


def _encode(fields: dict[str, str]) -> bytes:
    body = "".join(f"{key}: {value}\r\n" for key, value in fields.items())
    return (body + "\r\n").encode()


async def _originate() -> None:
    reader, writer = await asyncio.open_connection("127.0.0.1", AMI_PORT)
    try:
        await asyncio.wait_for(reader.readline(), 3)
        writer.write(
            _encode(
                {
                    "Action": "Login",
                    "Username": "clinic",
                    "Secret": ENV["AMI_SECRET"],
                    "Events": "off",
                }
            )
        )
        await writer.drain()
        login = await _read_message(reader)
        assert login is not None
        assert login.get("Response") == "Success"
        writer.write(
            _encode(
                {
                    "Action": "Originate",
                    "Channel": "Local/200@clinic",
                    "Application": "Wait",
                    "Data": "10",
                    "Async": "true",
                    "ActionID": "clinic-test-originate",
                }
            )
        )
        await writer.drain()
        response = await _read_message(reader)
        assert response is not None
        assert response.get("Response") == "Success", response
    finally:
        writer.close()
        await writer.wait_closed()


def _free_audiosocket_port() -> int:
    for port in range(22040, 22050):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                probe.bind(("0.0.0.0", port))  # noqa: S104 - test probe
            except OSError:
                continue
            return port
    pytest.skip("no free port in 22040-22049")


async def test_asterisk_audiosocket_handshake_and_redirect(  # noqa: PLR0915
    tmp_path: Path,
) -> None:
    port = _free_audiosocket_port()
    first_frame: asyncio.Future[tuple[int, bytes]] = asyncio.get_running_loop().create_future()
    closed: asyncio.Future[None] = asyncio.get_running_loop().create_future()

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            header = await asyncio.wait_for(reader.readexactly(3), 15)
            kind, length = struct.unpack(">BH", header)
            payload = await asyncio.wait_for(reader.readexactly(length), 5)
            if not first_frame.done():
                first_frame.set_result((kind, payload))
            await reader.read()
            if not closed.done():
                closed.set_result(None)
        except (ConnectionError, TimeoutError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()

    listener = await asyncio.start_server(handle, "0.0.0.0", port)  # noqa: S104 - container

    override = tmp_path / "compose.host.yaml"
    override.write_text(
        "services:\n"
        "  asterisk:\n"
        "    network_mode: host\n"
        "    ports: !override []\n"
        "    extra_hosts: !reset []\n",
        encoding="utf-8",
    )
    env_file = tmp_path / "sip.env"
    env_file.write_text(
        "\n".join(
            [
                f"HOST_LAN_IP={ENV['HOST_LAN_IP']}",
                f"SIP_PASSWORD_100={ENV['SIP_PASSWORD_100']}",
                f"SIP_PASSWORD_300={ENV['SIP_PASSWORD_300']}",
                f"AMI_SECRET={ENV['AMI_SECRET']}",
                f"AUDIOSOCKET_TARGET=127.0.0.1:{port}",
                f"AMI_PORT={AMI_PORT}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    up = _compose(env_file, "up", "-d", "--build", "asterisk", timeout=900, override=override)
    assert up.returncode == 0, f"{up.stdout}\n{up.stderr}"
    try:
        _wait_healthy(env_file, override=override)

        modules = _rx(env_file, "module show like audiosocket", override)
        assert "app_audiosocket.so" in modules
        assert "chan_audiosocket.so" in modules
        assert "res_audiosocket.so" in modules
        endpoints = _rx(env_file, "pjsip show endpoints", override)
        assert "Endpoint:  100" in endpoints
        assert "Endpoint:  300" in endpoints
        dialplan = _rx(env_file, "dialplan show 200@clinic", override)
        assert "AudioSocket" in dialplan

        await _originate()
        kind, payload = await asyncio.wait_for(first_frame, 20)
        assert kind == 0x01
        assert len(payload) == 16
        call_id = str(uuid.UUID(bytes=payload))

        ami = AmiClient("127.0.0.1", AMI_PORT, "clinic", ENV["AMI_SECRET"], timeout_s=5.0)
        found = None
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and found is None:
            found = await ami.find_channel(call_id)
            if found is None:
                await asyncio.sleep(0.5)
        assert found is not None
        result = await ami.redirect(call_id, 300)
        assert result.ok is True, result.detail
        await asyncio.wait_for(closed, 15)
    finally:
        listener.close()
        await listener.wait_closed()
        _compose(env_file, "down", "-v", "--remove-orphans", timeout=120, override=override)
