"""CLI doctor command (T10, S2)."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from clinic_voice_agent.adapters.cli.main import app

RUNNER = CliRunner()


def test_doctor_offline_exits_zero_and_skips_network_checks(tmp_path: Path) -> None:
    home = tmp_path / "home"
    result = RUNNER.invoke(app, ["doctor", "--offline"], env={"CLINIC_HOME": str(home)})
    assert result.exit_code == 0, result.output
    assert "Python" in result.output
    assert "sqlite-vec" in result.output


def test_doctor_json_reports_every_check(tmp_path: Path) -> None:
    home = tmp_path / "home"
    result = RUNNER.invoke(app, ["doctor", "--offline", "--json"], env={"CLINIC_HOME": str(home)})
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    names = {check["name"] for check in payload["checks"]}
    assert {"python", "data_dir", "sqlite_vec", "llm", "ports"} <= names
    assert payload["ok"] is True
