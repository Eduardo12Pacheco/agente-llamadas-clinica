"""Piper sidecar manager: isolated venv, detached process and status (T12, S26)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from clinic_voice_agent.adapters.audio.piper_sidecar import (
    NoInterpreter,
    SidecarManager,
    SidecarNotInstalled,
    SidecarStartError,
)
from clinic_voice_agent.config import Settings


class _Completed:
    returncode = 0


class _Process:
    def __init__(self, pid: int = 4321) -> None:
        self.pid = pid
        self.terminated = False
        self.killed = False
        self._poll = None

    def poll(self) -> int | None:
        return self._poll

    def terminate(self) -> None:
        self.terminated = True
        self._poll = 0

    def kill(self) -> None:
        self.killed = True
        self._poll = -9


class _Store:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.calls: list[tuple[str, str]] = []

    def ensure(self, kind: str, name: str, progress: Any = None) -> Path:
        del progress
        self.calls.append((kind, name))
        return self.directory


class _Response:
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        home=tmp_path,
        tts_engine="piper-http",
        tts_url="http://127.0.0.1:22030",
        tts_voice="es_ES-davefx-medium",
    )


def _manager(tmp_path: Path, **kwargs: Any) -> tuple[SidecarManager, _Store, dict[str, Any]]:
    store = _Store(tmp_path / "voices" / "es_ES-davefx-medium")
    store.directory.mkdir(parents=True)
    capture: dict[str, Any] = {"runs": [], "popen": [], "gets": []}

    def run(command: list[str], **options: Any) -> _Completed:
        capture["runs"].append((command, options))
        return _Completed()

    def popen(command: list[str], **options: Any) -> _Process:
        capture["popen"].append((command, options))
        return _Process()

    def http_get(url: str, **options: Any) -> _Response:
        capture["gets"].append((url, options))
        return _Response(200)

    manager = SidecarManager(
        _settings(tmp_path),
        store=store,  # type: ignore[arg-type]
        run=run,
        popen=popen,
        http_get=http_get,
        sleep=lambda _: None,
        kill_group=lambda pid: capture.setdefault("killed", pid),
        **kwargs,
    )
    return manager, store, capture


def test_install_creates_an_isolated_venv_and_downloads_the_voice(tmp_path: Path) -> None:
    manager, store, capture = _manager(tmp_path)

    info = manager.install()

    assert Path(info["venv"]).as_posix().endswith("tts/venv")
    assert store.calls == [("voice", "es_ES-davefx-medium")]
    assert capture["runs"]
    venv_command = capture["runs"][0][0]
    assert venv_command[:3] == [sys.executable, "-m", "venv"]
    pip_command = capture["runs"][1][0]
    assert Path(pip_command[0]).as_posix().endswith(("bin/python", "Scripts/python.exe"))
    assert pip_command[1:4] == ["-m", "pip", "install"]
    assert pip_command[4] == "piper-tts[http]==1.8.0"


def test_install_is_idempotent_when_the_venv_exists(tmp_path: Path) -> None:
    manager, _, capture = _manager(tmp_path)
    manager.install()
    runs_after_first = len(capture["runs"])
    manager.install()
    assert len(capture["runs"]) == runs_after_first


def test_missing_interpreter_raises_with_the_docker_alternative(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr("shutil.which", lambda name: None)
    manager, _, _ = _manager(tmp_path)
    with pytest.raises(NoInterpreter, match="Docker"):
        manager.install()


def _fake_venv(manager: SidecarManager) -> None:
    manager.venv_python.parent.mkdir(parents=True, exist_ok=True)
    manager.venv_python.write_text("#!/bin/sh\n", encoding="utf-8")


def test_start_spawns_piper_http_server_and_waits_for_info(tmp_path: Path) -> None:
    manager, _, capture = _manager(tmp_path)
    manager.install()
    _fake_venv(manager)
    capture["popen"].clear()
    capture["gets"].clear()

    info = manager.start()

    assert info["running"] is True
    command, options = capture["popen"][0]
    assert Path(command[0]).as_posix().endswith(("bin/python", "Scripts/python.exe"))
    assert command[1:3] == ["-m", "piper.http_server"]
    assert "es_ES-davefx-medium" in command
    assert "--data-dir" in command
    assert "--host" in command
    assert "127.0.0.1" in command
    assert "--port" in command
    assert "22030" in command
    assert options["start_new_session"] is True
    assert capture["gets"][0][0] == "http://127.0.0.1:22030/info"


def test_start_requires_install(tmp_path: Path) -> None:
    manager, _, _ = _manager(tmp_path)
    with pytest.raises(SidecarNotInstalled, match="tts install"):
        manager.start()


def test_start_fails_when_the_sidecar_never_answers(tmp_path: Path) -> None:
    manager, _, capture = _manager(tmp_path)
    manager.install()
    _fake_venv(manager)

    def failing(_url: str, **options: Any) -> _Response:
        del options
        raise OSError("down")

    manager._http_get = failing
    with pytest.raises(SidecarStartError, match="did not start"):
        manager.start()
    assert capture["popen"][0][0]  # attempted


def test_stop_terminates_the_process_group(tmp_path: Path) -> None:
    manager, _, capture = _manager(tmp_path)
    manager.install()
    _fake_venv(manager)
    manager.start()

    manager.stop()

    assert capture["killed"] == 4321
    assert manager.status()["running"] is False


def test_status_reports_install_and_health(tmp_path: Path) -> None:
    manager, _, _ = _manager(tmp_path)
    assert manager.status()["installed"] is False
    manager.install()
    _fake_venv(manager)
    status = manager.status()
    assert status["installed"] is True
    assert status["healthy"] is True
    assert status["voice"] == "es_ES-davefx-medium"


def test_install_propagates_pip_failures(tmp_path: Path) -> None:
    manager, _, _ = _manager(tmp_path)

    def failing(command: list[str], **options: Any) -> Any:
        del command, options
        raise subprocess.CalledProcessError(1, "pip")

    manager._run = failing
    with pytest.raises(subprocess.CalledProcessError):
        manager.install()
