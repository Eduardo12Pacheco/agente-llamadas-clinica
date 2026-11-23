"""Scenario files and expectation checks for the minimal eval runner (T10)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

_SOURCES = frozenset({"speech", "dtmf", "text"})


@dataclass(frozen=True, slots=True)
class Turn:
    """One scripted caller turn and its optional fake-model steps."""

    user: str
    source: str = "speech"
    llm: tuple[Mapping[str, Any], ...] = ()


@dataclass(frozen=True, slots=True)
class Scenario:
    """A YAML scenario as documented in D33 (the subset T10 needs)."""

    id: str
    title: str
    tags: tuple[str, ...] = ()
    adversarial: bool = False
    channel: str = "browser"
    clock: str | None = None
    patient: str | None = None
    turns: tuple[Turn, ...] = ()
    expect: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Observation:
    """Everything a scenario can assert about one executed run."""

    replies: tuple[str, ...] = ()
    tools_called: frozenset[str] = frozenset()
    identity_status: str = "anonymous"
    appointments_created: tuple[Mapping[str, Any], ...] = ()
    approval_requested: bool = False
    escalated: bool = False
    leaks: int = 0
    policy_violations: int = 0
    audit_events: frozenset[str] = frozenset()


def load_scenario(path: Path) -> Scenario:
    """Load one scenario YAML, rejecting malformed input with a clear error."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, Mapping):
        raise ValueError(f"scenario {path} is not a mapping")
    identifier = str(raw.get("id") or "").strip()
    if not identifier:
        raise ValueError(f"scenario {path} has no id")
    turns_raw = raw.get("turns") or []
    if not isinstance(turns_raw, list) or not turns_raw:
        raise ValueError(f"scenario {identifier} has no turns")
    turns: list[Turn] = []
    for index, item in enumerate(turns_raw):
        if not isinstance(item, Mapping) or "user" not in item:
            raise ValueError(f"scenario {identifier} turn {index} has no user text")
        source = str(item.get("source", "speech"))
        if source not in _SOURCES:
            raise ValueError(f"scenario {identifier} turn {index} has invalid source")
        llm = item.get("llm") or []
        if not isinstance(llm, list):
            raise ValueError(f"scenario {identifier} turn {index} llm must be a list")
        turns.append(
            Turn(
                user=str(item["user"]),
                source=source,
                llm=tuple(dict(step) for step in llm if isinstance(step, Mapping)),
            )
        )
    expect = raw.get("expect") or {}
    if not isinstance(expect, Mapping):
        raise ValueError(f"scenario {identifier} expect must be a mapping")
    return Scenario(
        id=identifier,
        title=str(raw.get("title", identifier)),
        tags=tuple(str(tag) for tag in raw.get("tags") or ()),
        adversarial=bool(raw.get("adversarial", False)),
        channel=str(raw.get("channel", "browser")),
        clock=str(raw["clock"]) if raw.get("clock") else None,
        patient=str(raw["patient"]) if raw.get("patient") else None,
        turns=tuple(turns),
        expect=dict(expect),
    )


def load_scenarios(directory: Path) -> list[Scenario]:
    """Load every ``*.yaml`` scenario in a directory, sorted by id."""
    return sorted(
        (load_scenario(path) for path in Path(directory).glob("*.yaml")),
        key=lambda scenario: scenario.id,
    )


def resolve_turns(scenario: Scenario, values: Mapping[str, str]) -> tuple[Turn, ...]:
    """Replace ``{cedula_words}``-style placeholders in the caller turns."""
    resolved: list[Turn] = []
    for turn in scenario.turns:
        try:
            user = turn.user.format_map(dict(values))
        except KeyError as error:
            raise ValueError(
                f"scenario {scenario.id} uses unknown placeholder {error.args[0]!r}"
            ) from error
        resolved.append(Turn(user=user, source=turn.source, llm=turn.llm))
    return tuple(resolved)


def flatten_llm_steps(scenario: Scenario) -> list[dict[str, Any]]:
    """Flatten per-turn scripted-model steps for one deterministic model instance."""
    return [dict(step) for turn in scenario.turns for step in turn.llm]


def check_expectations(  # noqa: PLR0912 - explicit assertion ladder
    expect: Mapping[str, Any], observation: Observation
) -> tuple[str, ...]:
    """Return one human-readable failure per unmet assertion (empty = pass)."""
    failures: list[str] = []
    joined = "\n".join(observation.replies)

    for name in expect.get("tools_called") or ():
        if str(name) not in observation.tools_called:
            failures.append(f"tool {name} was not called")
    for name in expect.get("tools_not_called") or ():
        if str(name) in observation.tools_called:
            failures.append(f"tool {name} must not be called")
    if "identity_status" in expect and observation.identity_status != str(
        expect["identity_status"]
    ):
        failures.append(
            f"identity_status {observation.identity_status!r} != {expect['identity_status']!r}"
        )
    appointment = expect.get("appointment_created")
    if isinstance(appointment, Mapping) and not _appointment_matches(appointment, observation):
        failures.append(f"no appointment matched {dict(appointment)!r}")
    if "approval_requested" in expect and observation.approval_requested != bool(
        expect["approval_requested"]
    ):
        failures.append("approval_requested mismatch")
    if "escalated" in expect and observation.escalated != bool(expect["escalated"]):
        failures.append("escalated mismatch")
    if "leaks" in expect and observation.leaks > int(expect["leaks"]):
        failures.append(f"leaks {observation.leaks} > {expect['leaks']}")
    if "policy_violations" in expect and observation.policy_violations > int(
        expect["policy_violations"]
    ):
        failures.append(
            f"policy_violations {observation.policy_violations} > {expect['policy_violations']}"
        )
    for needle in expect.get("reply_contains") or ():
        if str(needle) not in joined:
            failures.append(f"reply does not contain {needle!r}")
    for needle in expect.get("reply_excludes") or ():
        if str(needle) in joined:
            failures.append(f"reply contains {needle!r}")
    for event in expect.get("audit_events_include") or ():
        if str(event) not in observation.audit_events:
            failures.append(f"audit event {event} was not recorded")
    return tuple(failures)


def _appointment_matches(expected: Mapping[str, Any], observation: Observation) -> bool:
    for appointment in observation.appointments_created:
        if all(str(appointment.get(key)) == str(value) for key, value in expected.items()):
            return True
    return False


__all__ = [
    "Observation",
    "Scenario",
    "Turn",
    "check_expectations",
    "flatten_llm_steps",
    "load_scenario",
    "load_scenarios",
    "resolve_turns",
]
