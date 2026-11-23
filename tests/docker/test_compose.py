"""The compose bundle boots the app and TTS sidecar and serves the console (S55)."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

import httpx
import pytest

pytestmark = [pytest.mark.docker, pytest.mark.timeout(1800)]

REPO_ROOT = Path(__file__).resolve().parents[2]
BASE_URL = "http://127.0.0.1:22005"
COMPOSE = [
    "docker",
    "compose",
    "-f",
    "compose.yaml",
    "-f",
    "tests/docker/compose.test.yaml",
    "--profile",
    "app",
]


def _enabled() -> bool:
    return os.environ.get("CLINIC_RUN_DOCKER_TESTS") == "1"


def _run(args: list[str], *, timeout: int = 900) -> subprocess.CompletedProcess[str]:
    environment = {
        **os.environ,
        "CLINIC_ADMIN_PASSWORD": "test-only",
        "COMPOSE_PROJECT_NAME": "agente-llamadas-clinica",
    }
    return subprocess.run(  # noqa: S603 - fixed argv, no shell
        args,
        cwd=REPO_ROOT,
        env=environment,
        check=False,
        text=True,
        capture_output=True,
        timeout=timeout,
    )


def _wait_healthy(timeout_s: float = 240.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        result = _run(["docker", "compose", "ps", "-q", "app"], timeout=30)
        if not result.stdout.strip():
            pytest.fail("the app container exited before becoming healthy")
        try:
            response = httpx.get(f"{BASE_URL}/api/v1/health", timeout=1.0)
            if response.status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(2)
    logs = _run([*COMPOSE, "logs", "--no-color", "app"], timeout=60)
    pytest.fail(f"app did not become healthy in time:\n{logs.stdout}\n{logs.stderr}")


@pytest.mark.skipif(not _enabled(), reason="set CLINIC_RUN_DOCKER_TESTS=1 to run Docker tests")
def test_compose_app_and_tts_serve_the_console() -> None:
    if shutil.which("docker") is None:
        pytest.skip("docker is not installed")
    wheel = next(iter(sorted((REPO_ROOT / "dist").glob("*.whl"))), None)
    if wheel is None:
        pytest.fail("build the wheel first: pnpm -C ui build && uv build")

    fuser = shutil.which("fuser")
    if fuser is not None:
        subprocess.run(  # noqa: S603 - best-effort cleanup of a leftover T21 sidecar
            [fuser, "-k", "22030/tcp"], check=False, capture_output=True, text=True
        )

    up = _run([*COMPOSE, "up", "-d", "--build", "tts", "app"])
    assert up.returncode == 0, f"compose up failed:\n{up.stdout}\n{up.stderr}"
    try:
        _wait_healthy()
        health = httpx.get(f"{BASE_URL}/api/v1/health", timeout=5.0)
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        index = httpx.get(f"{BASE_URL}/", timeout=5.0)
        assert index.status_code == 200
        assert "Ceibo Console" in index.text
        credentials = json_credentials()
        assert {"recepcion", "clinician", "admin"} <= set(credentials)
    finally:
        down = _run([*COMPOSE, "down", "-v", "--remove-orphans"], timeout=180)
        assert down.returncode == 0, f"compose down failed:\n{down.stdout}\n{down.stderr}"


def json_credentials() -> dict[str, str]:
    """Read the demo credentials through the app container (no host path leak)."""
    result = _run(
        [
            "docker",
            "compose",
            "-f",
            "compose.yaml",
            "--profile",
            "app",
            "exec",
            "-T",
            "app",
            "cat",
            "/data/demo-credentials.json",
        ],
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    import json  # noqa: PLC0415 - only needed by this assertion

    payload = json.loads(result.stdout)
    assert isinstance(payload, dict)
    return {str(key): str(value) for key, value in payload.items()}
