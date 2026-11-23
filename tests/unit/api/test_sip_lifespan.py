"""The API lifespan starts and stops the AudioSocket listener (T15)."""

from __future__ import annotations

import socket
from pathlib import Path

from tests.unit.api.conftest import build_harness


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def test_sip_listener_starts_with_the_app_and_status_reports_it(tmp_path: Path) -> None:
    harness = build_harness(tmp_path, sip_enabled=True, audiosocket_port=_free_port())
    try:
        token = harness.login()
        status = harness.client.get("/api/v1/sip/status")
        assert status.status_code == 200
        body = status.json()
        assert body["enabled"] is True
        assert body["audiosocket_listening"] is True
        assert body["ami_ok"] is False
        assert body["endpoints"] == {"100": "offline", "300": "offline"}
        assert harness.state.audiosocket is not None
        assert harness.state.audiosocket.listening is True
        del token
    finally:
        harness.client.__exit__(None, None, None)
    assert harness.state.audiosocket is None
