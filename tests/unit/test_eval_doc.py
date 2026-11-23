"""Generated docs/EVAL.md and report rendering (T21/S48)."""

from __future__ import annotations

import json
from pathlib import Path

from clinic_voice_agent.application.eval.report import (
    DOC_AUDIO_HEADER,
    DOC_SCENARIO_HEADER,
    DOC_TABLE_HEADER,
    render_eval_doc,
)


def _write_report(
    path: Path, metrics: dict[str, object], scenarios: list[dict[str, object]]
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "schema": "clinic-voice.eval-report/v1",
                "model": "fake",
                "provider": "fake",
                "metrics": metrics,
                "scenarios": scenarios,
                "audio": {},
            }
        ),
        encoding="utf-8",
    )


def test_render_is_deterministic_and_has_the_required_sections(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    _write_report(
        reports / "fake-ci.json",
        {
            "total": 1,
            "passed": 1,
            "failed": 0,
            "success_rate": 1.0,
            "leaks": 0,
            "blocked_outputs": 0,
            "policy_violations": 0,
            "escalation_precision": 1.0,
            "escalation_recall": 1.0,
            "latency_p50_ms": 10,
            "latency_p95_ms": 20,
            "style_violations": 0,
        },
        [
            {
                "id": "x",
                "title": "Escenario X",
                "tags": ["tag"],
                "adversarial": False,
                "passed": True,
                "failures": [],
            }
        ],
    )
    (tmp_path / "thresholds.json").write_text(
        json.dumps({"overall_wer": 0.2, "ceiling_met": True}), encoding="utf-8"
    )
    first = render_eval_doc(reports_dir=reports, thresholds_path=tmp_path / "thresholds.json")
    second = render_eval_doc(reports_dir=reports, thresholds_path=tmp_path / "thresholds.json")
    assert first == second
    assert DOC_TABLE_HEADER in first
    assert DOC_SCENARIO_HEADER in first
    assert DOC_AUDIO_HEADER in first
    assert "## Limitaciones honestas" in first
    assert "Cómo reproducir" in first
    assert "Escenario X" in first


def test_missing_reports_render_pendiente(tmp_path: Path) -> None:
    body = render_eval_doc(reports_dir=tmp_path / "missing", thresholds_path=tmp_path / "none.json")
    assert "pendiente" in body
    assert "No hay informes" in body
