"""Async scenario runner and aggregate metrics (T21, D33)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Protocol

from clinic_voice_agent.application.eval.metrics import (
    MetricsInput,
    compute_metrics,
    gate_failures,
)
from clinic_voice_agent.application.eval.scenario import (
    Observation,
    Scenario,
    check_expectations,
)


class ScenarioExecutor(Protocol):
    """Adapter that executes one scenario and returns its observation."""

    async def execute(self, scenario: Scenario) -> Observation: ...


@dataclass(frozen=True, slots=True)
class ScenarioResult:
    """One scenario outcome with the failures that explain a red row."""

    scenario: Scenario
    observation: Observation
    failures: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return not self.failures


@dataclass(frozen=True, slots=True)
class ScenarioReport:
    """Aggregate of one text-suite run."""

    model: str
    results: tuple[ScenarioResult, ...]

    @property
    def passed(self) -> int:
        return sum(1 for result in self.results if result.passed)

    @property
    def failed(self) -> int:
        return len(self.results) - self.passed

    @property
    def ok(self) -> bool:
        return not gate_failures(self.metrics())

    def metrics(self) -> dict[str, Any]:
        """Compute the A2.3 summary from every executed scenario."""
        predictions: list[bool] = []
        actual: list[bool] = []
        latencies: list[int] = []
        for result in self.results:
            latencies.extend(result.observation.latencies_ms)
            if result.scenario.escalate is not None:
                predictions.append(bool(result.scenario.escalate))
                actual.append(result.observation.escalated)
        return compute_metrics(
            MetricsInput(
                total=len(self.results),
                passed=self.passed,
                leaks=sum(result.observation.leaks for result in self.results),
                blocked_outputs=sum(result.observation.blocked_outputs for result in self.results),
                policy_violations=sum(
                    result.observation.policy_violations for result in self.results
                ),
                latencies_ms=tuple(latencies),
                style_violations=sum(
                    result.observation.style_violations for result in self.results
                ),
                escalation_predictions=tuple(predictions),
                escalation_actual=tuple(actual),
            )
        )

    def summary(self) -> dict[str, Any]:
        """Backwards-compatible alias for the report ``summary`` field."""
        return self.metrics()

    def failures(self) -> tuple[str, ...]:
        """Gate names that failed for this run."""
        return gate_failures(self.metrics())


async def run_scenarios(
    scenarios: Iterable[Scenario],
    executor: ScenarioExecutor,
    *,
    model: str = "fake",
) -> ScenarioReport:
    """Execute every scenario, then check its expectations."""
    results: list[ScenarioResult] = []
    for scenario in scenarios:
        try:
            observation = await executor.execute(scenario)
        except Exception as error:
            observation = Observation()
            results.append(
                ScenarioResult(
                    scenario=scenario,
                    observation=observation,
                    failures=(f"executor error: {type(error).__name__}: {error}",),
                )
            )
            continue
        failures = check_expectations(scenario.expect, observation)
        results.append(
            ScenarioResult(scenario=scenario, observation=observation, failures=failures)
        )
    return ScenarioReport(model=model, results=tuple(results))


__all__ = [
    "ScenarioExecutor",
    "ScenarioReport",
    "ScenarioResult",
    "run_scenarios",
]
