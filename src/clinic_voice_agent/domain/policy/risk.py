"""Contextual risk assessment for tool calls (S9, D19 step 8)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from clinic_voice_agent.domain.models import Risk
from clinic_voice_agent.domain.policy.tools import ToolSpec

APPROVAL_THRESHOLD_HOURS = 24.0


@dataclass(frozen=True, slots=True)
class RiskFacts:
    """Business facts the application supplies to assess a write operation."""

    hours_until_start: float | None = None
    reschedules_last_24h: int = 0


@dataclass(frozen=True, slots=True)
class RiskAssessment:
    """Result of the contextual risk rules."""

    level: Risk
    rule_id: str
    requires_approval: bool


def assess_risk(  # noqa: PLR0911
    tool: ToolSpec,
    args: Mapping[str, Any],
    facts: RiskFacts | None = None,
) -> RiskAssessment:
    """Return the effective risk of a call, including contextual rules.

    ``args`` is accepted because later rules (refunds, third changes) may need
    it; the current rules only use ``facts`` and the tool's base risk.
    """
    del args
    resolved = facts or RiskFacts()

    if tool.name == "report_emergency":
        return RiskAssessment(Risk.PRIORITY, "emergency_priority", requires_approval=False)

    if tool.name == "cancel_appointment":
        hours = resolved.hours_until_start
        if hours is not None and hours < APPROVAL_THRESHOLD_HOURS:
            return RiskAssessment(Risk.HIGH, "cancel_lt_24h", requires_approval=True)
        return RiskAssessment(Risk.MEDIUM, "cancel_standard", requires_approval=False)

    if tool.name == "reschedule_appointment":
        if resolved.reschedules_last_24h >= 1:
            return RiskAssessment(Risk.HIGH, "second_reschedule_24h", requires_approval=True)
        return RiskAssessment(Risk.MEDIUM, "reschedule_standard", requires_approval=False)

    if tool.name == "book_appointment":
        return RiskAssessment(Risk.MEDIUM, "book_standard", requires_approval=False)

    rule_id = f"base_{tool.base_risk.value}"
    return RiskAssessment(
        level=tool.base_risk,
        rule_id=rule_id,
        requires_approval=tool.base_risk is Risk.HIGH,
    )
