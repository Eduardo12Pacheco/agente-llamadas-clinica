"""Integration: a simulator scenario runs through the API and persists its call."""

from __future__ import annotations

import time
from pathlib import Path

from tests.unit.api.conftest import build_harness


def test_scenario_play_produces_transcript_and_latency(tmp_path: Path) -> None:
    harness = build_harness(tmp_path)
    try:
        token = harness.login()
        played = harness.client.post(
            "/api/v1/sim/scenarios/precios-y-horarios/play",
            headers={"X-CSRF-Token": token},
        )
        assert played.status_code == 200
        call_id = played.json()["call_id"]
        deadline = time.monotonic() + 10
        body = None
        while time.monotonic() < deadline:
            response = harness.client.get(f"/api/v1/calls/{call_id}")
            if response.status_code == 200:
                candidate = response.json()
                if any(turn["role"] == "agent" for turn in candidate["turns"]):
                    body = candidate
                    break
            time.sleep(0.1)
        assert body is not None
        texts = [turn["text"] for turn in body["turns"]]
        assert any("limpieza" in text.lower() for text in texts)
        assert body["events"]
    finally:
        harness.client.__exit__(None, None, None)
