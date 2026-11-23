"""`clinic-voice ui build`: build the React console with pnpm (T17)."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

PNPM_HINT = "install pnpm 12.21.0 with a user-level install (never corepack)"


def repository_root() -> Path:
    """Return the source checkout root (four parents above this module)."""
    return Path(__file__).resolve().parents[4]


def ui_directory(root: Path | None = None) -> Path:
    """Return the ``ui/`` directory for a source checkout or a frozen bundle."""
    return (root or repository_root()) / "ui"


def ui_build_command(
    *,
    root: Path | None = None,
    which: Callable[[str], str | None] = shutil.which,
    runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> int:
    """Run ``pnpm install --frozen-lockfile`` and ``pnpm build``; return an exit code."""
    directory = ui_directory(root)
    if not (directory / "package.json").is_file():
        print(f"ui build: no ui/package.json at {directory}; run from a source checkout")
        return 3
    pnpm = which("pnpm")
    if pnpm is None:
        print(f"ui build: pnpm was not found; {PNPM_HINT}")
        return 3
    commands: Sequence[Sequence[str]] = (
        (pnpm, "install", "--frozen-lockfile"),
        (pnpm, "build"),
    )
    for command in commands:
        try:
            completed = runner(
                list(command),
                cwd=directory,
                check=False,
                text=True,
            )
        except OSError as error:
            print(f"ui build: could not run pnpm: {error}")
            return 3
        if completed.returncode != 0:
            print(f"ui build: {' '.join(command)} failed with exit code {completed.returncode}")
            return 1
    print("ui build: interface built into src/clinic_voice_agent/web/static")
    return 0


__all__ = ["PNPM_HINT", "repository_root", "ui_build_command", "ui_directory"]
