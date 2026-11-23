"""E2E smoke: the built SPA is served for every operator route (T20)."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

PORT = 22002
BASE = f"http://127.0.0.1:{PORT}"
pytestmark = pytest.mark.e2e

ROUTES = (
    "/",
    "/llamadas",
    "/llamadas/00000000-0000-4000-8000-000000000000",
    "/simulador",
    "/aprobaciones",
    "/agenda",
    "/auditoria",
    "/trazas",
    "/evaluacion",
    "/ajustes",
)


def _wait_health(process: subprocess.Popen[str], timeout_s: float = 60.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if process.poll() is not None:
            output = process.stdout.read() if process.stdout else ""
            raise AssertionError(f"serve exited early ({process.returncode}): {output}")
        try:
            if httpx.get(f"{BASE}/api/v1/health", timeout=0.5).status_code == 200:
                return
        except httpx.HTTPError:
            time.sleep(0.2)
    raise AssertionError("serve did not become healthy in time")


def test_ui_smoke_serves_built_spa(tmp_path: Path) -> None:
    api_dir = Path(__file__).resolve().parents[2] / "src" / "clinic_voice_agent" / "web" / "static"
    if not (api_dir / "index.html").is_file():
        pytest.skip("the UI build is missing; run `clinic-voice ui build` first")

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
        with httpx.Client(base_url=BASE, timeout=5) as client:
            for route in ROUTES:
                response = client.get(route)
                assert response.status_code == 200, route
                assert 'id="root"' in response.text, route
            theme = client.get("/theme-init.js")
            assert theme.status_code == 200
            assert "javascript" in theme.headers["content-type"]
            worklet = client.get("/worklets/capture.worklet.js")
            assert worklet.status_code == 200
            assert "javascript" in worklet.headers["content-type"]
            index = client.get("/")
            assert "/assets/" in index.text
            assert '<script src="/theme-init.js"></script>' in index.text
            assert "clinic_voice_agent.web" not in index.text
            assert client.get("/..%2fsecret").status_code == 404
            assert client.get("/..%2f..%2fetc%2fpasswd").status_code == 404
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
