"""The PyInstaller onedir bundle is complete and GPL-free (S53, D29)."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.slow

REPO_ROOT = Path(__file__).resolve().parents[2]
BUNDLE_DIR = Path(
    os.environ.get("CLINIC_BUNDLE_DIR", REPO_ROOT / "dist" / "clinic-voice")
).resolve()

GPL_PATH = re.compile(r"(^|[/\\])(piper|phonemizer|espeakng|espeak-ng)([/\\]|$)", re.IGNORECASE)
GPL_LICENSE = re.compile(r"\b(A?GPL-3|GPL-3|GPLv3|GNU General Public License)\b", re.IGNORECASE)
LGPL_LICENSE = re.compile(r"\bLGPL\b", re.IGNORECASE)


def _bundle_files() -> list[Path]:
    if not BUNDLE_DIR.is_dir():
        pytest.skip(f"bundle not built at {BUNDLE_DIR}; run pyinstaller first")
    return [path for path in BUNDLE_DIR.rglob("*") if path.is_file()]


def test_bundle_has_the_executable_and_runtime_assets() -> None:
    files = _bundle_files()
    executable = BUNDLE_DIR / "clinic-voice"
    assert executable.is_file(), "the onedir tree must contain the clinic-voice executable"
    relative = {path.relative_to(BUNDLE_DIR).as_posix() for path in files}
    for required in (
        "clinic_voice_agent/resources/kb/servicios-y-precios.md",
        "clinic_voice_agent/resources/kb-internal/protocolo-recepcion.md",
        "clinic_voice_agent/resources/models/silero_vad.onnx",
        "clinic_voice_agent/resources/holidays.json",
        "clinic_voice_agent/adapters/persistence/migrations/env.py",
        "clinic_voice_agent/adapters/persistence/migrations/versions/0001_initial.py",
        "clinic_voice_agent/web/static/index.html",
    ):
        assert any(entry.endswith(required) for entry in relative), f"bundle is missing {required}"


def test_bundle_contains_no_gpl_engine() -> None:
    offenders = [path for path in _bundle_files() if GPL_PATH.search(path.as_posix())]
    assert offenders == [], f"GPL engine files leaked into the bundle: {offenders[:5]}"


def test_bundle_distribution_metadata_has_no_gpl_license() -> None:
    offenders: list[str] = []
    for path in _bundle_files():
        if path.name != "METADATA" or "dist-info" not in path.as_posix():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        license_lines = [
            line
            for line in text.splitlines()
            if line.startswith(("License:", "Classifier: License"))
        ]
        for line in license_lines:
            if LGPL_LICENSE.search(line):
                continue
            if GPL_LICENSE.search(line):
                offenders.append(f"{path.parent.name}: {line}")
    assert offenders == [], f"GPL-licensed distributions in the bundle: {offenders}"


def test_bundle_has_sqlite_vec_loadable_library() -> None:
    names = {path.name.lower() for path in _bundle_files()}
    assert any(name.startswith("vec0") for name in names), "sqlite-vec vec0 library is missing"
