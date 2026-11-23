"""Recording with spoken consent end to end through the WAV demo (S15, T16)."""

from __future__ import annotations

import os
import subprocess
import sys
import wave
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_call_demo_records_after_consent_and_purges(tmp_path: Path) -> None:
    home = tmp_path / "home"
    env = {
        **os.environ,
        "CLINIC_HOME": str(home),
        "CLINIC_RECORDING_ENABLED": "true",
        "CLINIC_DEMO": "true",
        "NO_COLOR": "1",
    }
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
            str(tmp_path / "reply.wav"),
        ],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "Esta llamada será grabada" in result.stdout
    recordings = list((home / "recordings").glob("*.wav"))
    assert len(recordings) == 1
    with wave.open(str(recordings[0]), "rb") as handle:
        assert handle.getnchannels() == 2
        assert handle.getframerate() == 16000
        assert handle.getnframes() > 0

    purge = subprocess.run(
        [sys.executable, "-m", "clinic_voice_agent", "recordings", "purge", "--days", "0"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert purge.returncode == 0, purge.stderr
    assert not recordings[0].exists()


def test_call_demo_without_recording_neither_consents_nor_writes(tmp_path: Path) -> None:
    home = tmp_path / "home"
    env = {
        **os.environ,
        "CLINIC_HOME": str(home),
        "CLINIC_DEMO": "true",
        "CLINIC_RECORDING_ENABLED": "false",
        "NO_COLOR": "1",
    }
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
            str(tmp_path / "reply.wav"),
        ],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "Esta llamada será grabada" not in result.stdout
    assert not list((home / "recordings").glob("*.wav"))
