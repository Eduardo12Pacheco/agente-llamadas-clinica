"""Shared pytest fixtures and global test configuration."""

from __future__ import annotations

import socket
from collections.abc import Iterator
from ipaddress import ip_address
from pathlib import Path

import pytest
from hypothesis import settings


class NetworkBlocked(RuntimeError):
    """Raised when a test tries to reach a non-loopback network address."""


def _is_loopback(host: str) -> bool:
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return host in {"localhost", "localhost.localdomain"}


@pytest.fixture(autouse=True)
def block_network(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """Block outbound network connections unless the test is marked ``network``."""
    if request.node.get_closest_marker("network") is not None:
        yield
        return

    original_connect = socket.socket.connect

    def guarded_connect(self: socket.socket, address: object) -> None:
        if isinstance(address, tuple) and len(address) >= 2:
            host = str(address[0])
            if not _is_loopback(host):
                raise NetworkBlocked(f"network access to {host} is blocked in tests")
        original_connect(self, address)  # type: ignore[arg-type]

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    yield


@pytest.fixture
def tmp_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point ``CLINIC_HOME`` at an isolated temporary directory."""
    home = tmp_path / "clinic-home"
    home.mkdir()
    monkeypatch.setenv("CLINIC_HOME", str(home))
    return home


settings.register_profile("ci", max_examples=150, derandomize=True, deadline=None)
settings.load_profile("ci")
