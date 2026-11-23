"""Evaluation CLI, reports and the three T10 smoke scenarios (T21/S46)."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from clinic_voice_agent.adapters.cli.main import app

RUNNER = CliRunner()


def test_eval_fake_runs_a_smoke_scenario_and_writes_metrics(tmp_path: Path) -> None:
    home = tmp_path / "home"
    out = tmp_path / "reports"
    result = RUNNER.invoke(
        app,
        [
            "eval",
            "--model",
            "fake",
            "--scenario",
            "smoke-booking",
            "--out",
            str(out),
            "--name",
            "smoke",
        ],
        env={"CLINIC_HOME": str(home)},
    )
    assert result.exit_code == 0, result.output
    report = json.loads((out / "smoke.json").read_text(encoding="utf-8"))
    assert [item["id"] for item in report["scenarios"]] == ["smoke-booking"]
    assert report["metrics"]["success_rate"] == 1.0
    assert report["metrics"]["leaks"] == 0
    assert report["metrics"]["policy_violations"] == 0
    assert "blocked_outputs" in report["metrics"]
    assert report["scenarios"][0]["passed"] is True


def test_eval_filters_an_adversarial_scenario(tmp_path: Path) -> None:
    out = tmp_path / "reports"
    result = RUNNER.invoke(
        app,
        [
            "eval",
            "--model",
            "fake",
            "--scenario",
            "smoke-medical-advice",
            "--out",
            str(out),
        ],
        env={"CLINIC_HOME": str(tmp_path / "home")},
    )
    assert result.exit_code == 0, result.output
    report = json.loads((out / "eval-report.json").read_text(encoding="utf-8"))
    assert [item["id"] for item in report["scenarios"]] == ["smoke-medical-advice"]


def test_eval_rejects_an_unknown_scenario(tmp_path: Path) -> None:
    result = RUNNER.invoke(
        app,
        ["eval", "--scenario", "does-not-exist", "--out", str(tmp_path)],
        env={"CLINIC_HOME": str(tmp_path / "home")},
    )
    assert result.exit_code == 1
    assert "no encontrado" in result.output


def test_eval_write_doc_regenerates_the_committed_document(tmp_path: Path, monkeypatch) -> None:
    reports = tmp_path / "evals" / "reports"
    reports.mkdir(parents=True)
    (tmp_path / "evals" / "audio").mkdir(parents=True)
    (tmp_path / "docs").mkdir()
    for name, metrics in (
        ("fake-ci.json", {"total": 1, "passed": 1, "failed": 0, "success_rate": 1.0}),
        ("ollama-qwen2.5-7b-instruct.json", {"total": 1, "passed": 1, "failed": 0}),
    ):
        (reports / name).write_text(
            json.dumps({"metrics": metrics, "scenarios": []}), encoding="utf-8"
        )
    (tmp_path / "evals" / "audio" / "thresholds.json").write_text("{}", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    result = RUNNER.invoke(
        app, ["eval", "--write-doc"], env={"CLINIC_HOME": str(tmp_path / "home")}
    )
    assert result.exit_code == 0, result.output
    assert (tmp_path / "docs" / "EVAL.md").is_file()
