"""End-to-end offline demo: ``clinic-voice chat --demo`` (T10, S3)."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e

REPO_ROOT = Path(__file__).resolve().parents[2]


def _run_chat_demo(home: Path) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "CLINIC_HOME": str(home),
        "NO_COLOR": "1",
        "TERM": "dumb",
    }
    env.pop("CLINIC_LLM_PROVIDER", None)
    return subprocess.run(
        [sys.executable, "-m", "clinic_voice_agent", "chat", "--demo"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )


def test_chat_demo_completes_a_booking_offline(tmp_path: Path) -> None:
    home = tmp_path / "home"
    result = _run_chat_demo(home)
    assert result.returncode == 0, result.stderr
    output = result.stdout + result.stderr
    assert "[tool] find_available_slots" in output
    assert "[policy] needs_identity" in output
    assert "Escuché: dos, ocho" in output
    assert "[tool] book_appointment" in output
    assert "Listo. Su cita quedó agendada" in output
    assert "Traceback" not in output

    with sqlite3.connect(home / "clinic.db") as connection:
        rows = connection.execute(
            "select id, patient_id, service_code, status from appointments "
            "where patient_id='P0003' and status='scheduled'"
        ).fetchall()
    assert len(rows) == 1
    assert rows[0][2] == "LIM"
    assert rows[0][3] == "scheduled"
