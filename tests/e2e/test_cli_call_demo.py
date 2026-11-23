"""The offline WAV call demo runs end to end (T13, S4)."""

from __future__ import annotations

import os
import subprocess
import sys
import wave
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_call_demo_wav_writes_reply_audio(tmp_path: Path) -> None:
    out = tmp_path / "reply.wav"
    env = {**os.environ, "CLINIC_HOME": str(tmp_path / "home"), "NO_COLOR": "1"}
    result = subprocess.run(  # noqa: S603 - fixed argv, no shell
        [
            sys.executable,
            "-m",
            "clinic_voice_agent",
            "call",
            "--demo",
            "--wav",
            "tests/fixtures/audio/hola_ceibo.wav",
            "--out",
            str(out),
        ],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "[tool] find_available_slots" in result.stdout
    assert "Latencia por etapa" in result.stdout
    assert "Traceback" not in result.stderr
    with wave.open(str(out), "rb") as handle:
        assert handle.getframerate() == 16000
        assert handle.getnchannels() == 1
        assert handle.getnframes() > 16000
