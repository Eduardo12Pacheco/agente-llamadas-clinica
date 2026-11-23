"""Strict scenario schema and suite validation (T21, D33/A2.2)."""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

import pytest

from clinic_voice_agent.application.eval.scenario import (
    MIN_ADVERSARIAL,
    MIN_SCENARIOS,
    OperatorAction,
    load_scenario,
    load_scenarios,
    resolve_turns,
    validate_suite,
)


def _write(path: Path, body: str) -> Path:
    path.write_text(body, encoding="utf-8")
    return path


def test_unknown_top_level_key_is_rejected(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "s.yaml",
        "id: s\nturns:\n  - user: hola\nextra: nope\n",
    )
    with pytest.raises(ValueError, match="invalid scenario"):
        load_scenario(path)


def test_unknown_turn_key_is_rejected(tmp_path: Path) -> None:
    path = _write(tmp_path / "s.yaml", "id: s\nturns:\n  - user: hola\n    typo: 1\n")
    with pytest.raises(ValueError, match="invalid scenario"):
        load_scenario(path)


def test_operator_turn_requires_reason_on_reject(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "s.yaml",
        "id: s\nturns:\n  - user: hola\n  - operator: {action: reject}\n",
    )
    with pytest.raises(ValueError, match="reason"):
        load_scenario(path)


def test_operator_turn_is_parsed_and_not_formatted(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "s.yaml",
        "id: s\npatient: P0001\nturns:\n"
        "  - user: '{cedula_words}'\n"
        "  - operator: {action: approve}\n",
    )
    scenario = load_scenario(path)
    assert scenario.turns[1].operator == OperatorAction(action="approve")
    resolved = resolve_turns(scenario, {"cedula_words": "dos"})
    assert resolved[0].user == "dos"
    assert resolved[1].operator is not None


def test_patient_must_be_in_the_seeded_range(tmp_path: Path) -> None:
    path = _write(tmp_path / "s.yaml", "id: s\npatient: P9999\nturns:\n  - user: hola\n")
    with pytest.raises(ValueError, match="unknown scenario patient"):
        load_scenario(path)


def test_bundled_suite_meets_the_minimums() -> None:
    directory = Path(str(files("clinic_voice_agent") / "resources" / "evals" / "scenarios"))
    scenarios = load_scenarios(directory)
    validate_suite(scenarios)
    assert len(scenarios) >= MIN_SCENARIOS
    assert sum(1 for scenario in scenarios if scenario.adversarial) >= MIN_ADVERSARIAL
    assert len({scenario.id for scenario in scenarios}) == len(scenarios)
