"""`clinic-voice ui build` command contract (T17, S2)."""

from __future__ import annotations

import subprocess
from pathlib import Path

from clinic_voice_agent.adapters.cli import ui as ui_module


def _root(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "ui").mkdir(parents=True)
    (root / "ui" / "package.json").write_text("{}", encoding="utf-8")
    return root


def test_ui_build_runs_frozen_install_then_build(tmp_path: Path) -> None:
    root = _root(tmp_path)
    calls: list[list[str]] = []

    def runner(command, **kwargs):  # type: ignore[no-untyped-def]
        calls.append(list(command))
        assert kwargs["cwd"] == root / "ui"
        return subprocess.CompletedProcess(command, 0)

    assert (
        ui_module.ui_build_command(root=root, which=lambda _: "/usr/bin/pnpm", runner=runner) == 0
    )
    assert calls == [
        ["/usr/bin/pnpm", "install", "--frozen-lockfile"],
        ["/usr/bin/pnpm", "build"],
    ]


def test_ui_build_reports_a_missing_pnpm_with_exit_3(tmp_path: Path) -> None:
    root = _root(tmp_path)
    assert ui_module.ui_build_command(root=root, which=lambda _: None) == 3


def test_ui_build_without_a_checkout_returns_3(tmp_path: Path) -> None:
    assert ui_module.ui_build_command(root=tmp_path, which=lambda _: "/usr/bin/pnpm") == 3


def test_ui_build_propagates_a_failing_command(tmp_path: Path) -> None:
    root = _root(tmp_path)

    def runner(command, **kwargs):  # type: ignore[no-untyped-def]
        return subprocess.CompletedProcess(command, 2)

    assert (
        ui_module.ui_build_command(root=root, which=lambda _: "/usr/bin/pnpm", runner=runner) == 1
    )
