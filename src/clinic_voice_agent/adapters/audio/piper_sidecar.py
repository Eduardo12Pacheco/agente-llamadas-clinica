"""Isolated Piper sidecar manager (T12, S26/D9).

The GPL engine is installed into a private virtual environment under the data
directory and started as a separate process group. Nothing in this module (or
anywhere else in the package) imports Piper: the HTTP boundary is the only
contract.
"""

from __future__ import annotations

import atexit
import os
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from clinic_voice_agent.adapters.audio.model_store import ModelStore
from clinic_voice_agent.config import Settings

PIPER_PACKAGE = "piper-tts[http]==1.8.0"
START_TIMEOUT_S = 60.0
HEALTH_TIMEOUT_S = 2.0

RunCallable = Callable[..., subprocess.CompletedProcess[Any]]
PopenCallable = Callable[..., subprocess.Popen[Any]]
HttpGetCallable = Callable[..., Any]
KillGroupCallable = Callable[[int], None]


class NoInterpreter(RuntimeError):
    """No Python 3.12 interpreter is available to create the sidecar venv."""


class SidecarNotInstalled(RuntimeError):
    """The private Piper virtual environment does not exist yet."""


class SidecarStartError(RuntimeError):
    """The Piper HTTP server did not become healthy in time."""


def _kill_process_group(pid: int) -> None:
    os.killpg(os.getpgid(pid), signal.SIGTERM)


class SidecarManager:
    """Install, start, stop and inspect the isolated Piper engine."""

    def __init__(  # noqa: PLR0913 - injectable collaborators for tests
        self,
        settings: Settings,
        *,
        store: ModelStore | None = None,
        run: RunCallable | None = None,
        popen: PopenCallable | None = None,
        http_get: HttpGetCallable | None = None,
        sleep: Callable[[float], None] | None = None,
        kill_group: KillGroupCallable | None = None,
    ) -> None:
        self._settings = settings
        self._store = store or ModelStore.bundled(settings.home)
        self._run = run or subprocess.run
        self._popen = popen or subprocess.Popen
        self._http_get = http_get or httpx.get
        self._sleep = sleep or time.sleep
        self._kill_group = kill_group or _kill_process_group
        self._process: subprocess.Popen[Any] | None = None
        self._atexit_registered = False

    # --- paths -------------------------------------------------------------
    @property
    def venv_dir(self) -> Path:
        return self._settings.home / "tts" / "venv"

    @property
    def venv_python(self) -> Path:
        if sys.platform == "win32":
            return self.venv_dir / "Scripts" / "python.exe"
        return self.venv_dir / "bin" / "python"

    @property
    def marker(self) -> Path:
        return self.venv_dir / ".piper-installed"

    @property
    def base_url(self) -> str:
        return self._settings.tts_url.rstrip("/")

    def _port(self) -> int:
        parsed = urlparse(self._settings.tts_url)
        return parsed.port or 22030

    # --- installation ------------------------------------------------------
    def _interpreter(self) -> tuple[str, list[str]]:
        """Return the base interpreter and the command that creates a venv."""
        if not getattr(sys, "frozen", False):
            return sys.executable, [sys.executable, "-m", "venv"]
        uv = shutil.which("uv")
        if uv:
            return uv, [uv, "venv", "--python", "3.12"]
        for candidate in ("python3.12", "python3", "py"):
            found = shutil.which(candidate)
            if found:
                if candidate == "py":
                    return found, [found, "-3.12", "-m", "venv"]
                return found, [found, "-m", "venv"]
        raise NoInterpreter(
            "No Python 3.12 interpreter found to create the Piper venv. "
            "Install uv/python3.12, or run the Piper Docker container with "
            "`docker compose --profile tts up tts`."
        )

    def install(self, *, voice: str | None = None) -> dict[str, Any]:
        """Create the private venv, install Piper and download the voice."""
        voice = voice or self._settings.tts_voice
        if not self.marker.is_file():
            base_python, create_command = self._interpreter()
            del base_python
            self.venv_dir.mkdir(parents=True, exist_ok=True)
            if not self.venv_python.is_file():
                self._run([*create_command, str(self.venv_dir)], check=True)
            self._run(
                [str(self.venv_python), "-m", "pip", "install", PIPER_PACKAGE],
                check=True,
            )
            self.marker.write_text(PIPER_PACKAGE, encoding="utf-8")
        self._store.ensure("voice", voice)
        return self.status()

    # --- process lifecycle -------------------------------------------------
    def start(self, *, voice: str | None = None) -> dict[str, Any]:
        """Start the Piper HTTP server and wait until ``/info`` answers."""
        if not self.venv_python.is_file():
            raise SidecarNotInstalled(
                "Piper is not installed in this data directory; run `clinic-voice tts install`."
            )
        voice = voice or self._settings.tts_voice
        command = [
            str(self.venv_python),
            "-m",
            "piper.http_server",
            "-m",
            voice,
            "--data-dir",
            str(self._settings.voices_dir / voice),
            "--host",
            "127.0.0.1",
            "--port",
            str(self._port()),
        ]
        self._process = self._popen(command, start_new_session=True)
        if not self._atexit_registered:
            atexit.register(self.stop)
            self._atexit_registered = True
        for _ in range(int(START_TIMEOUT_S / 0.5)):
            if self._healthy():
                return self.status()
            self._sleep(0.5)
        self.stop()
        raise SidecarStartError(
            f"Piper did not start within {int(START_TIMEOUT_S)} s; "
            "check `clinic-voice tts status` or the container logs."
        )

    def stop(self) -> None:
        """Terminate the sidecar process group, if any."""
        process = self._process
        self._process = None
        if process is None or process.poll() is not None:
            return
        try:
            self._kill_group(process.pid)
        except OSError:
            process.terminate()
        wait = getattr(process, "wait", None)
        if callable(wait):
            try:
                wait(timeout=5)
            except Exception:
                process.kill()

    def wait(self) -> int:
        """Block until the sidecar exits (used by the foreground ``tts serve``)."""
        if self._process is None:
            return 0
        return int(self._process.wait())

    def status(self) -> dict[str, Any]:
        """Return install/running/health information as plain JSON-friendly data."""
        running = self._process is not None and self._process.poll() is None
        return {
            "installed": self.venv_python.is_file(),
            "venv": str(self.venv_dir),
            "running": running,
            "healthy": self._healthy(),
            "url": self.base_url,
            "voice": self._settings.tts_voice,
            "pid": self._process.pid if running and self._process is not None else None,
        }

    # --- internals ---------------------------------------------------------
    def _healthy(self) -> bool:
        try:
            response = self._http_get(f"{self.base_url}/info", timeout=HEALTH_TIMEOUT_S)
        except Exception:
            return False
        return int(getattr(response, "status_code", 0)) == httpx.codes.OK


__all__ = [
    "PIPER_PACKAGE",
    "NoInterpreter",
    "SidecarManager",
    "SidecarNotInstalled",
    "SidecarStartError",
]
