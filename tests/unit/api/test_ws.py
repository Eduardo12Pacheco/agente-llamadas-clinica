"""Browser WebSocket protocol tests (D13, S31, T14)."""

from __future__ import annotations

import json

import pytest
from starlette.websockets import WebSocketDisconnect

WS_URL = "/api/v1/ws/call"
ORIGIN = {"origin": "http://testserver"}


def _receive_until_audio(websocket, *, limit: int = 200) -> tuple[bool, set[str], list[dict]]:
    audio = False
    types: set[str] = set()
    transcripts: list[dict] = []
    for _ in range(limit):
        message = websocket.receive()
        if message.get("bytes"):
            audio = True
            continue
        text = message.get("text")
        if not text:
            continue
        payload = json.loads(text)
        types.add(payload.get("type", ""))
        if payload.get("type") == "transcript":
            transcripts.append(payload)
        if payload.get("type") == "latency":
            return audio, types, transcripts
    return audio, types, transcripts


def test_ws_call_streams_ready_transcript_and_pcm(api) -> None:
    api.login()
    with api.client.websocket_connect(WS_URL, headers=ORIGIN) as websocket:
        websocket.send_json({"type": "start", "input_label": "test-browser"})
        ready = websocket.receive_json()
        assert ready["type"] == "ready"
        assert ready["frame_ms"] == 20
        assert ready["sample_rate"] == 16000
        websocket.send_json({"type": "text", "text": "Hola, quiero una cita"})
        audio, types, transcripts = _receive_until_audio(websocket)
        assert audio is True
        assert "transcript" in types
        assert any(item["role"] == "agent" for item in transcripts)
        assert any(item["role"] == "caller" for item in transcripts)
        websocket.send_json({"type": "hangup"})


def test_ws_rejects_wrong_binary_frame_size(api) -> None:
    api.login()
    with api.client.websocket_connect(WS_URL, headers=ORIGIN) as websocket:
        websocket.send_json({"type": "start"})
        assert websocket.receive_json()["type"] == "ready"
        websocket.send_bytes(b"\x00" * 100)
        error = None
        for _ in range(100):
            message = websocket.receive()
            if message.get("text"):
                payload = json.loads(message["text"])
                if payload.get("type") == "error":
                    error = payload
                    break
        assert error is not None
        assert error["code"] == "invalid_audio_frame"
        websocket.send_json({"type": "hangup"})


def test_ws_rejects_bad_origin(api) -> None:
    api.login()
    with (
        pytest.raises(WebSocketDisconnect) as caught,
        api.client.websocket_connect(WS_URL, headers={"origin": "http://evil.example"}),
    ):
        pass
    assert caught.value.code == 4403


def test_ws_rejects_unauthenticated(api) -> None:
    with (
        pytest.raises(WebSocketDisconnect) as caught,
        api.client.websocket_connect(WS_URL, headers=ORIGIN),
    ):
        pass
    assert caught.value.code == 4401
