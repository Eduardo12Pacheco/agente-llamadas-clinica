"""Minimal async scenario runner (T10; the full metrics arrive in T21)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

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
    """Aggregate of one run (pass/fail only; metrics are T21)."""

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
        return self.failed == 0

    def summary(self) -> dict[str, int | str]:
        return {
            "model": self.model,
            "total": len(self.results),
            "passed": self.passed,
            "failed": self.failed,
        }


async def run_scenarios(
    scenarios: Iterable[Scenario],
    executor: ScenarioExecutor,
    *,
    model: str = "fake",
) -> ScenarioReport:
    """Execute every scenario, then check its expectations."""
    results: list[ScenarioResult] = []
    for scenario in scenarios:
        observation = await executor.execute(scenario)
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
