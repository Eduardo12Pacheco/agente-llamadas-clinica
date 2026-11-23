"""The SDK examples run offline with only the public API (T10, S1)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e

REPO_ROOT = Path(__file__).resolve().parents[2]


def _run_example(name: str, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "CLINIC_HOME": str(tmp_path / "home"), "NO_COLOR": "1"}
    return subprocess.run(  # noqa: S603 - fixed argv, no shell
        [sys.executable, "-I", f"examples/{name}"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )


def test_scripted_wav_example_exits_zero(tmp_path: Path) -> None:
    result = _run_example("02_scripted_call_wav.py", tmp_path)
    assert result.returncode == 0, result.stderr
    assert "Audio del agente" in result.stdout
    assert "Traceback" not in result.stderr


def test_custom_telephony_example_exits_zero(tmp_path: Path) -> None:
    result = _run_example("03_custom_telephony.py", tmp_path)
    assert result.returncode == 0, result.stderr
    assert "Frames de audio enviados" in result.stdout
    assert "Traceback" not in result.stderr


def test_text_booking_example_exits_zero(tmp_path: Path) -> None:
    env = {**os.environ, "CLINIC_HOME": str(tmp_path / "home"), "NO_COLOR": "1"}
    result = subprocess.run(
        [sys.executable, "-I", "examples/01_text_booking.py"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "book_appointment" in result.stdout
    assert "Traceback" not in result.stderr
