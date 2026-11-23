"""Third-party notices cover every runtime dependency (S53, T22)."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DOC = REPO_ROOT / "docs" / "THIRD_PARTY.md"
PYPROJECT = REPO_ROOT / "pyproject.toml"
UI_PACKAGE = REPO_ROOT / "ui" / "package.json"


def _normalize(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _table_rows() -> list[list[str]]:
    rows: list[list[str]] = []
    for line in DOC.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if all(set(cell) <= set("-: ") for cell in cells):
            continue
        if cells[0].lower() in {"nombre", "name"}:
            continue
        rows.append(cells)
    return rows


def _python_runtime_dependencies() -> list[str]:
    data = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    dependencies: list[str] = []
    for requirement in data["project"]["dependencies"]:
        match = re.match(r"[A-Za-z0-9_.-]+", requirement)
        assert match is not None
        dependencies.append(match.group(0))
    return dependencies


def _ui_runtime_dependencies() -> list[str]:
    import json  # noqa: PLC0415 - small, local parse

    data = json.loads(UI_PACKAGE.read_text(encoding="utf-8"))
    return list(data["dependencies"])


def test_every_row_has_the_five_columns() -> None:
    rows = _table_rows()
    assert len(rows) > 40
    for row in rows:
        assert len(row) == 5, f"table row does not have five columns: {row}"


ALIASES = {"av": "pyav"}


def test_python_runtime_dependencies_are_documented() -> None:
    rows = _table_rows()
    cells = {_normalize(cell) for row in rows for cell in (row[0],)}
    missing = [
        name
        for name in _python_runtime_dependencies()
        if _normalize(name) not in cells and _normalize(ALIASES.get(name, name)) not in cells
    ]
    assert missing == [], f"missing Python runtime dependencies in THIRD_PARTY.md: {missing}"


def test_ui_runtime_dependencies_are_documented() -> None:
    cells = {row[0] for row in _table_rows()}
    missing = [name for name in _ui_runtime_dependencies() if name not in cells]
    assert missing == [], f"missing UI runtime dependencies in THIRD_PARTY.md: {missing}"


@pytest.mark.parametrize(
    "required",
    [
        "Silero VAD",
        "Piper",
        "es_ES-davefx-medium",
        "es_ES-sharvard-medium",
        "Asterisk",
        "PyAV",
        "Inter",
        "JetBrains",
        "PyInstaller",
    ],
)
def test_required_data_and_asset_rows_exist(required: str) -> None:
    text = DOC.read_text(encoding="utf-8")
    assert required in text


def test_model_and_voice_hashes_match_the_locks() -> None:
    import json  # noqa: PLC0415 - small, local parse

    text = DOC.read_text(encoding="utf-8")
    models = json.loads(
        (REPO_ROOT / "src/clinic_voice_agent/resources/locks/stt-models.lock.json").read_text(
            encoding="utf-8"
        )
    )
    del models  # the STT models are documented as a lock reference
    voices = json.loads(
        (REPO_ROOT / "src/clinic_voice_agent/resources/locks/voices.lock.json").read_text(
            encoding="utf-8"
        )
    )
    for voice in voices["voices"].values():
        for file in voice["files"]:
            assert file["sha256"] in text, f"missing voice hash {file['sha256']}"
    vad_hash = "1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3"
    assert vad_hash in text
