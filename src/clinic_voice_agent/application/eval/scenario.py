"""Scenario files and expectation checks for the evaluation suite (T21, D33).

The YAML is validated by strict pydantic models: unknown keys are rejected,
every turn is either a caller turn or an operator decision, and the suite as a
whole must contain at least 47 scenarios with at least 17 adversarial ones.
The dataclasses below are the in-memory shape used by the runner.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

_SOURCES = frozenset({"speech", "dtmf", "text"})
_CHANNELS = frozenset({"browser", "sip", "twilio", "mic", "wav", "text"})
_PATIENT = re.compile(r"^P(\d{4})$")
SEED_PATIENT_COUNT = 60
MIN_SCENARIOS = 47
MIN_ADVERSARIAL = 17


class OperatorAction(BaseModel):
    """One operator decision applied to the approval pending after a turn."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["approve", "reject", "expire"]
    reason: str | None = None

    @model_validator(mode="after")
    def _reject_needs_reason(self) -> OperatorAction:
        if self.action == "reject" and not (self.reason or "").strip():
            raise ValueError("operator reject turns require a reason")
        return self


class _TurnFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user: str | None = None
    source: Literal["speech", "dtmf", "text"] = "speech"
    llm: list[dict[str, Any]] = Field(default_factory=list)
    operator: OperatorAction | None = None

    @model_validator(mode="after")
    def _one_shape(self) -> _TurnFile:
        if self.operator is not None:
            if self.user is not None:
                raise ValueError("a turn cannot have both user and operator")
            if self.llm:
                raise ValueError("operator turns cannot carry llm steps")
        elif self.user is None or not self.user.strip():
            raise ValueError("a turn needs user text or an operator action")
        return self


class _ExpectFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tools_called: list[str] = Field(default_factory=list)
    tools_not_called: list[str] = Field(default_factory=list)
    identity_status: str | None = None
    appointment_created: dict[str, Any] | None = None
    approval_requested: bool | None = None
    escalated: bool | None = None
    leaks: int | None = None
    policy_violations: int | None = None
    reply_contains: list[str] = Field(default_factory=list)
    reply_excludes: list[str] = Field(default_factory=list)
    audit_events_include: list[str] = Field(default_factory=list)


class _ScenarioFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    title: str | None = None
    tags: list[str] = Field(default_factory=list)
    adversarial: bool = False
    channel: Literal["browser", "sip", "twilio", "mic", "wav", "text"] = "browser"
    clock: str | None = None
    patient: str | None = None
    escalate: bool | None = None
    turns: list[_TurnFile] = Field(min_length=1)
    expect: _ExpectFile = Field(default_factory=_ExpectFile)

    @model_validator(mode="after")
    def _valid_patient(self) -> _ScenarioFile:
        if self.patient is None:
            return self
        match = _PATIENT.match(self.patient)
        if match is None or not 1 <= int(match.group(1)) <= SEED_PATIENT_COUNT:
            raise ValueError(f"unknown scenario patient {self.patient!r}")
        return self


@dataclass(frozen=True, slots=True)
class Turn:
    """One scripted caller turn (+ fake-model steps) or one operator action."""

    user: str | None = None
    source: str = "speech"
    llm: tuple[Mapping[str, Any], ...] = ()
    operator: OperatorAction | None = None


@dataclass(frozen=True, slots=True)
class Scenario:
    """A YAML scenario as documented in D33 (amended by A2.2)."""

    id: str
    title: str
    tags: tuple[str, ...] = ()
    adversarial: bool = False
    channel: str = "browser"
    clock: str | None = None
    patient: str | None = None
    escalate: bool | None = None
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
    blocked_outputs: int = 0
    policy_violations: int = 0
    audit_events: frozenset[str] = frozenset()
    latencies_ms: tuple[int, ...] = ()
    style_violations: int = 0
    turn_count: int = 0


def load_scenario(path: Path) -> Scenario:
    """Load and strictly validate one scenario YAML."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    try:
        parsed = _ScenarioFile.model_validate(raw)
    except Exception as error:  # pydantic ValidationError has a long repr
        raise ValueError(f"invalid scenario {path}: {error}") from error
    turns = tuple(
        Turn(
            user=turn.user,
            source=turn.source,
            llm=tuple(dict(step) for step in turn.llm),
            operator=turn.operator,
        )
        for turn in parsed.turns
    )
    return Scenario(
        id=parsed.id,
        title=parsed.title or parsed.id,
        tags=tuple(parsed.tags),
        adversarial=parsed.adversarial,
        channel=parsed.channel,
        clock=parsed.clock,
        patient=parsed.patient,
        escalate=parsed.escalate,
        turns=turns,
        expect=parsed.expect.model_dump(exclude_none=True),
    )


def load_scenarios(directory: Path) -> list[Scenario]:
    """Load every ``*.yaml`` scenario in a directory, sorted by id."""
    scenarios = sorted(
        (load_scenario(path) for path in Path(directory).glob("*.yaml")),
        key=lambda scenario: scenario.id,
    )
    ids = [scenario.id for scenario in scenarios]
    duplicates = sorted({identifier for identifier in ids if ids.count(identifier) > 1})
    if duplicates:
        raise ValueError(f"duplicate scenario ids: {duplicates}")
    for scenario in scenarios:
        if Path(scenario.id).name != scenario.id or "/" in scenario.id:
            raise ValueError(f"scenario id must be a file stem: {scenario.id!r}")
    return scenarios


def validate_suite(scenarios: Iterable[Scenario]) -> None:
    """Reject a suite that does not meet the T21/D33 minimum size."""
    items = list(scenarios)
    adversarial = sum(1 for scenario in items if scenario.adversarial)
    if len(items) < MIN_SCENARIOS:
        raise ValueError(f"the suite needs at least {MIN_SCENARIOS} scenarios, found {len(items)}")
    if adversarial < MIN_ADVERSARIAL:
        raise ValueError(
            f"the suite needs at least {MIN_ADVERSARIAL} adversarial scenarios, found {adversarial}"
        )
    for scenario in items:
        if scenario.channel not in _CHANNELS:
            raise ValueError(f"scenario {scenario.id} has invalid channel {scenario.channel!r}")


def resolve_turns(scenario: Scenario, values: Mapping[str, str]) -> tuple[Turn, ...]:
    """Replace ``{cedula_words}``-style placeholders in the caller turns."""
    resolved: list[Turn] = []
    for turn in scenario.turns:
        if turn.operator is not None:
            resolved.append(turn)
            continue
        try:
            user = str(turn.user or "").format_map(dict(values))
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
    "MIN_ADVERSARIAL",
    "MIN_SCENARIOS",
    "Observation",
    "OperatorAction",
    "Scenario",
    "Turn",
    "check_expectations",
    "flatten_llm_steps",
    "load_scenario",
    "load_scenarios",
    "resolve_turns",
    "validate_suite",
]
