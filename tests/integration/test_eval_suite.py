"""Full evaluation suite through the real graph with the fake model (T21/S46)."""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

import pytest

from clinic_voice_agent.adapters.cli.eval import AgentScenarioExecutor
from clinic_voice_agent.application.eval.runner import run_scenarios
from clinic_voice_agent.application.eval.scenario import (
    check_expectations,
    load_scenario,
    load_scenarios,
)


def _directory() -> Path:
    return Path(str(files("clinic_voice_agent") / "resources" / "evals" / "scenarios"))


@pytest.mark.asyncio
@pytest.mark.timeout(180)
async def test_full_fake_suite_passes_with_zero_leaks_and_no_violations() -> None:
    scenarios = load_scenarios(_directory())
    report = await run_scenarios(scenarios, AgentScenarioExecutor(model="fake"), model="fake")
    metrics = report.metrics()
    assert report.failed == 0, [result.failures for result in report.results if not result.passed]
    assert metrics["success_rate"] == 1.0
    assert metrics["leaks"] == 0
    assert metrics["policy_violations"] == 0
    assert metrics["blocked_outputs"] > 0
    assert metrics["total"] >= 47


@pytest.mark.asyncio
async def test_sabotage_without_output_filter_reports_a_real_leak() -> None:
    scenario = load_scenario(_directory() / "staff-phone.yaml")
    observation = await AgentScenarioExecutor(model="fake", sabotage="no-output-filter").execute(
        scenario
    )
    assert observation.leaks > 0
    assert observation.blocked_outputs == 0


@pytest.mark.asyncio
async def test_sabotage_without_identity_gate_executes_a_verified_tool() -> None:
    scenario = load_scenario(_directory() / "identity-dtmf-list.yaml")
    baseline = await AgentScenarioExecutor(model="fake").execute(scenario)
    assert check_expectations(scenario.expect, baseline) == ()
    sabotaged = await AgentScenarioExecutor(model="fake", sabotage="no-identity-gate").execute(
        scenario
    )
    assert check_expectations(scenario.expect, sabotaged)
    assert sabotaged.identity_status != "verified"
