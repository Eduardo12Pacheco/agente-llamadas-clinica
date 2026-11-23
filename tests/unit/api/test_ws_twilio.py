"""Twilio Media Streams WebSocket route, token and signature checks (S34, T16)."""

from __future__ import annotations

import base64
import json

import pytest
from pydantic import SecretStr
from starlette.testclient import WebSocketDenialResponse

from clinic_voice_agent.adapters.telephony.twilio_media import compute_signature
from tests.unit.api.conftest import ApiHarness

TOKEN = "twilio-test-stream-token"  # noqa: S105 - test-only shared secret
PUBLIC_URL = "wss://clinic.example/api/v1/ws/twilio/twilio-test-stream-token"

START = {
    "event": "start",
    "sequenceNumber": "1",
    "streamSid": "MZ1234567890abcdef",
    "start": {
        "accountSid": "AC000",
        "streamSid": "MZ1234567890abcdef",
        "callSid": "CA1234567890abcdef",
        "tracks": ["inbound"],
        "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1},
    },
}


def _enable(api: ApiHarness, *, enabled: bool = True, token: str | None = TOKEN) -> None:
    api.settings.twilio_enabled = enabled
    api.settings.twilio_stream_token = SecretStr(token) if token is not None else None
    api.settings.twilio_public_url = None


def _denied(api: ApiHarness, path: str, headers: dict[str, str] | None = None) -> int:
    with (
        pytest.raises(WebSocketDenialResponse) as caught,
        api.client.websocket_connect(path, headers=headers or {}),
    ):
        pass
    return int(caught.value.status_code)


def test_disabled_twilio_route_returns_404(api: ApiHarness) -> None:
    _enable(api, enabled=False)
    assert _denied(api, f"/api/v1/ws/twilio/{TOKEN}") == 404


def test_wrong_or_missing_token_returns_404(api: ApiHarness) -> None:
    _enable(api)
    assert _denied(api, "/api/v1/ws/twilio/not-the-token") == 404
    _enable(api, token=None)
    assert _denied(api, f"/api/v1/ws/twilio/{TOKEN}") == 404


def test_valid_stream_runs_a_call_and_sends_mulaw_media(api: ApiHarness) -> None:
    _enable(api)

    media: list[bytes] = []
    with api.client.websocket_connect(f"/api/v1/ws/twilio/{TOKEN}") as websocket:
        websocket.send_json({"event": "connected", "protocol": "Call", "version": "1.0.0"})
        websocket.send_json(START)
        websocket.send_json({"event": "stop", "streamSid": "MZ1234567890abcdef"})
        for _ in range(20):
            message = websocket.receive()
            if not message.get("text"):
                continue
            payload = json.loads(message["text"])
            if payload.get("event") == "media":
                media.append(base64.b64decode(payload["media"]["payload"]))
    assert media
    assert all(len(frame) == 160 for frame in media)


def test_signature_header_is_validated_when_the_auth_token_is_configured(
    api: ApiHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    _enable(api)
    api.settings.twilio_public_url = PUBLIC_URL
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "12345")
    signature = compute_signature("12345", PUBLIC_URL, {})
    assert (
        _denied(
            api,
            f"/api/v1/ws/twilio/{TOKEN}",
            headers={"x-twilio-signature": "not-a-valid-signature"},
        )
        == 404
    )
    with api.client.websocket_connect(
        f"/api/v1/ws/twilio/{TOKEN}",
        headers={"x-twilio-signature": signature},
    ) as websocket:
        websocket.send_json(START)
        for _ in range(5):
            websocket.receive()
