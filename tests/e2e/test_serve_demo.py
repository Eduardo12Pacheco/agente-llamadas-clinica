"""End-to-end: ``clinic-voice serve --demo`` boots the API and demo login (T14)."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

PORT = 22002
BASE = f"http://127.0.0.1:{PORT}/api/v1"
pytestmark = pytest.mark.e2e


def _wait_health(process: subprocess.Popen[str], timeout_s: float = 60.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if process.poll() is not None:
            output = process.stdout.read() if process.stdout else ""
            raise AssertionError(f"serve exited early ({process.returncode}): {output}")
        try:
            response = httpx.get(f"{BASE}/health", timeout=0.5)
            if response.status_code == 200:
                return
        except httpx.HTTPError:
            time.sleep(0.2)
    raise AssertionError("serve did not become healthy in time")


def test_serve_demo_health_login_and_calls(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    environment = {
        "PATH": str(Path(sys.executable).parent),
        "CLINIC_HOME": str(home),
        "PYTHONUNBUFFERED": "1",
    }
    process = subprocess.Popen(  # noqa: S603 - fixed argv, no shell
        [
            sys.executable,
            "-m",
            "clinic_voice_agent",
            "serve",
            "--demo",
            "--port",
            str(PORT),
            "--no-open",
        ],
        cwd=Path(__file__).resolve().parents[2],
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        _wait_health(process)
        health = httpx.get(f"{BASE}/health", timeout=2).json()
        assert health["status"] == "ok"
        schema = httpx.get(f"{BASE}/openapi.json", timeout=5).json()
        assert len(schema["paths"]) >= 25

        credentials = json.loads((home / "demo-credentials.json").read_text(encoding="utf-8"))
        assert {"recepcion", "clinician", "admin"} <= set(credentials)
        with httpx.Client(base_url=BASE, timeout=5) as client:
            login = client.post(
                "/auth/login",
                json={"username": "recepcion", "password": credentials["recepcion"]},
            )
            assert login.status_code == 200
            csrf = login.json()["csrf_token"]
            assert client.get("/calls").status_code == 200
            assert client.get("/auth/me").json()["csrf_token"] == csrf
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
