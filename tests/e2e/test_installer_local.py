"""End-to-end installer test against a locally served fake release (S54, T22)."""

from __future__ import annotations

import hashlib
import os
import queue
import shutil
import stat
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e

REPO_ROOT = Path(__file__).resolve().parents[2]
BASH = shutil.which("bash")
TAR = shutil.which("tar")
VERSION = "9.9.9"
ASSET = f"clinic-voice-{VERSION}-linux-x64.tar.gz"


def _make_bundle(root: Path) -> Path:
    payload = root / "payload" / "clinic-voice"
    payload.mkdir(parents=True)
    binary = payload / "clinic-voice"
    binary.write_text("#!/bin/sh\necho 'clinic-voice 9.9.9'\n", encoding="utf-8")
    binary.chmod(binary.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    (payload / "runtime.txt").write_text("fake onedir payload\n", encoding="utf-8")
    archive = root / ASSET
    subprocess.run(  # noqa: S603 - fixed argv, no shell
        [TAR or "tar", "-czf", str(archive), "-C", str(root / "payload"), "clinic-voice"],
        check=True,
    )
    return archive


def _write_sums(directory: Path, digest: str, asset: str = ASSET) -> None:
    (directory / "SHA256SUMS").write_text(f"{digest}  {asset}\n", encoding="utf-8")


def _start_server(directory: Path) -> Iterator[str]:
    process = subprocess.Popen(  # noqa: S603 - fixed argv, no shell
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "serve_release_dir.py"),
            str(directory),
        ],
        cwd=REPO_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    line_queue: queue.Queue[str] = queue.Queue()

    def read_line() -> None:
        assert process.stdout is not None
        line_queue.put(process.stdout.readline().strip())

    reader = threading.Thread(target=read_line, daemon=True)
    reader.start()
    try:
        port = line_queue.get(timeout=15)
        assert port.isdigit(), f"server did not report a port: {port!r}"
        yield f"http://127.0.0.1:{port}"
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()


def _installer_env(tmp_path: Path) -> dict[str, str]:
    return {
        **os.environ,
        "CLINIC_INSTALL_DIR": str(tmp_path / "install"),
        "CLINIC_BIN_DIR": str(tmp_path / "bin"),
        "HOME": str(tmp_path / "home"),
    }


def _run_installer(
    args: list[str], environment: dict[str, str], *, timeout: int = 120
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed argv, no shell
        [BASH or "bash", str(REPO_ROOT / "install.sh"), *args],
        cwd=REPO_ROOT,
        env=environment,
        check=False,
        text=True,
        capture_output=True,
        timeout=timeout,
    )


def test_installer_install_idempotence_checksum_and_uninstall(tmp_path: Path) -> None:
    if BASH is None:
        pytest.skip("bash is not available")
    release = tmp_path / "release"
    release.mkdir()
    archive = _make_bundle(release)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    _write_sums(release, digest)
    environment = _installer_env(tmp_path)
    (tmp_path / "home").mkdir()
    started = time.monotonic()
    server_iterator = _start_server(release)
    base_url = next(server_iterator)
    try:
        check = _run_installer(["--version", VERSION, "--check"], environment)
        assert check.returncode == 0, check.stderr
        assert "prerequisites ok" in check.stdout

        first = _run_installer(["--version", VERSION, "--base-url", base_url], environment)
        assert first.returncode == 0, first.stderr + first.stdout
        assert "installed" in first.stdout
        current = tmp_path / "install" / "current"
        assert current.is_symlink()
        launcher = tmp_path / "bin" / "clinic-voice"
        assert launcher.is_symlink()
        version = subprocess.run(  # noqa: S603 - fixed argv, no shell
            [str(launcher)], check=False, text=True, capture_output=True
        )
        assert version.returncode == 0
        assert "clinic-voice 9.9.9" in version.stdout

        second = _run_installer(["--version", VERSION, "--base-url", base_url], environment)
        assert second.returncode == 0, second.stderr
        assert "ya instalado" in second.stdout

        uninstall = _run_installer(["--uninstall"], environment)
        assert uninstall.returncode == 0, uninstall.stderr
        assert not (tmp_path / "install").exists()
        assert not launcher.exists()
        assert time.monotonic() - started < 120
    finally:
        server_iterator.close()


def test_installer_refuses_a_bad_checksum(tmp_path: Path) -> None:
    if BASH is None:
        pytest.skip("bash is not available")
    release = tmp_path / "release"
    release.mkdir()
    _make_bundle(release)
    _write_sums(release, "0" * 64)
    environment = _installer_env(tmp_path)
    (tmp_path / "home").mkdir()
    server_iterator = _start_server(release)
    base_url = next(server_iterator)
    try:
        result = _run_installer(["--version", VERSION, "--base-url", base_url], environment)
        assert result.returncode != 0
        assert "checksum mismatch" in result.stderr
        assert not (tmp_path / "install" / "current").exists()
        assert not (tmp_path / "bin" / "clinic-voice").exists()
    finally:
        server_iterator.close()


def test_installer_rejects_an_unsupported_flag(tmp_path: Path) -> None:
    if BASH is None:
        pytest.skip("bash is not available")
    result = _run_installer(["--definitely-not-a-flag"], _installer_env(tmp_path))
    assert result.returncode == 2
    assert "unknown option" in result.stderr


def test_powershell_installer_parses() -> None:
    pwsh = shutil.which("pwsh")
    if pwsh is None:
        pytest.skip("pwsh is not available")
    probe = subprocess.run(  # noqa: S603 - fixed argv, no shell
        [pwsh, "-NoProfile", "-Command", "1"],
        check=False,
        text=True,
        capture_output=True,
        timeout=30,
    )
    if probe.returncode != 0:
        pytest.skip("pwsh is a mise shim without a configured version")
    result = subprocess.run(  # noqa: S603 - fixed argv, no shell
        [
            pwsh,
            "-NoProfile",
            "-Command",
            f"$null = [scriptblock]::Create((Get-Content -Raw '{REPO_ROOT}/install.ps1')); 1",
        ],
        check=False,
        text=True,
        capture_output=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
