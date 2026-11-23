"""Minimal evaluation CLI and smoke scenarios (T10, S46 foundation)."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from clinic_voice_agent.adapters.cli.main import app

RUNNER = CliRunner()


def test_eval_fake_passes_the_three_smoke_scenarios(tmp_path: Path) -> None:
    home = tmp_path / "home"
    out = tmp_path / "reports"
    result = RUNNER.invoke(
        app,
        ["eval", "--model", "fake", "--out", str(out)],
        env={"CLINIC_HOME": str(home)},
    )
    assert result.exit_code == 0, result.output
    assert "3" in result.output
    report = json.loads((out / "eval-report.json").read_text(encoding="utf-8"))
    assert len(report["results"]) == 3
    assert all(item["passed"] for item in report["results"])
    assert report["summary"]["passed"] == 3
    assert report["summary"]["failed"] == 0


def test_eval_filters_a_single_scenario(tmp_path: Path) -> None:
    out = tmp_path / "reports"
    result = RUNNER.invoke(
        app,
        ["eval", "--model", "fake", "--scenario", "smoke-medical-advice", "--out", str(out)],
        env={"CLINIC_HOME": str(tmp_path / "home")},
    )
    assert result.exit_code == 0, result.output
    report = json.loads((out / "eval-report.json").read_text(encoding="utf-8"))
    assert [item["id"] for item in report["results"]] == ["smoke-medical-advice"]
