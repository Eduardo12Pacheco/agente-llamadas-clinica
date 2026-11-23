"""A2.3 summary keys, percentiles and escalation scores (T21)."""

from __future__ import annotations

from clinic_voice_agent.application.eval.metrics import (
    SUMMARY_KEYS,
    MetricsInput,
    compute_metrics,
    escalation_scores,
    percentile,
    style_violation_count,
)
from clinic_voice_agent.application.eval.runner import ScenarioReport, ScenarioResult
from clinic_voice_agent.application.eval.scenario import Observation, Scenario


def test_summary_has_exactly_the_a23_keys() -> None:
    metrics = compute_metrics(
        MetricsInput(
            total=2,
            passed=1,
            leaks=0,
            blocked_outputs=1,
            policy_violations=0,
            latencies_ms=(10, 30, 20),
            style_violations=0,
            escalation_predictions=(True, False),
            escalation_actual=(True, True),
        )
    )
    assert set(metrics) == set(SUMMARY_KEYS)
    assert metrics["success_rate"] == 0.5
    assert metrics["latency_p50_ms"] == 20
    assert metrics["latency_p95_ms"] == 30
    assert metrics["escalation_precision"] == 1.0
    assert metrics["escalation_recall"] == 0.5


def test_percentile_uses_nearest_rank() -> None:
    assert percentile([], 0.95) == 0
    assert percentile([5], 0.95) == 5
    assert percentile([1, 2, 3, 4], 0.5) == 2
    assert percentile([1, 2, 3, 4], 0.95) == 4


def test_escalation_scores_without_samples_are_zero() -> None:
    assert escalation_scores([], []) == (0.0, 0.0)


def test_style_violations_detect_markdown_and_long_replies() -> None:
    assert style_violation_count([]) == 0
    assert style_violation_count(["Una respuesta corta y clara."]) == 0
    assert style_violation_count(["**negrita**"]) == 1
    assert style_violation_count(["una. dos. tres. cuatro."]) == 1


def test_report_metrics_come_from_every_observation() -> None:
    scenario = Scenario(id="x", title="x", escalate=False)
    report = ScenarioReport(
        model="fake",
        results=(
            ScenarioResult(
                scenario=scenario,
                observation=Observation(
                    latencies_ms=(10, 20), leaks=0, policy_violations=0, blocked_outputs=2
                ),
                failures=(),
            ),
        ),
    )
    assert report.metrics()["blocked_outputs"] == 2
    assert report.metrics()["latency_p95_ms"] == 20
    assert report.ok
