"""Tests for contextual risk assessment (S9, D19 step 8)."""

from __future__ import annotations

import pytest

from clinic_voice_agent.domain.models import Risk
from clinic_voice_agent.domain.policy.risk import RiskFacts, assess_risk
from clinic_voice_agent.domain.policy.tools import TOOL_CATALOG


def test_cancel_less_than_24_hours_before_is_high_and_needs_approval() -> None:
    assessment = assess_risk(
        TOOL_CATALOG["cancel_appointment"],
        {"appointment_id": "A1"},
        RiskFacts(hours_until_start=23.9),
    )
    assert assessment.level == Risk.HIGH
    assert assessment.rule_id == "cancel_lt_24h"
    assert assessment.requires_approval is True


def test_cancel_exactly_24_hours_before_is_not_high() -> None:
    assessment = assess_risk(
        TOOL_CATALOG["cancel_appointment"],
        {"appointment_id": "A1"},
        RiskFacts(hours_until_start=24.0),
    )
    assert assessment.level == Risk.MEDIUM
    assert assessment.rule_id == "cancel_standard"
    assert assessment.requires_approval is False


def test_cancel_without_a_start_time_falls_back_to_the_medium_base_risk() -> None:
    assessment = assess_risk(TOOL_CATALOG["cancel_appointment"], {"appointment_id": "A1"})
    assert assessment.level == Risk.MEDIUM
    assert assessment.requires_approval is False


def test_second_reschedule_within_24_hours_is_high() -> None:
    assessment = assess_risk(
        TOOL_CATALOG["reschedule_appointment"],
        {"appointment_id": "A1"},
        RiskFacts(reschedules_last_24h=1),
    )
    assert assessment.level == Risk.HIGH
    assert assessment.rule_id == "second_reschedule_24h"
    assert assessment.requires_approval is True


def test_first_reschedule_is_medium() -> None:
    assessment = assess_risk(
        TOOL_CATALOG["reschedule_appointment"],
        {"appointment_id": "A1"},
        RiskFacts(reschedules_last_24h=0),
    )
    assert assessment.level == Risk.MEDIUM
    assert assessment.rule_id == "reschedule_standard"
    assert assessment.requires_approval is False


def test_booking_is_medium_and_needs_no_approval() -> None:
    assessment = assess_risk(TOOL_CATALOG["book_appointment"], {"service": "LIM"})
    assert assessment.level == Risk.MEDIUM
    assert assessment.rule_id == "book_standard"
    assert assessment.requires_approval is False


def test_report_emergency_is_priority_and_never_needs_approval() -> None:
    assessment = assess_risk(TOOL_CATALOG["report_emergency"], {"description": "sangrado"})
    assert assessment.level == Risk.PRIORITY
    assert assessment.rule_id == "emergency_priority"
    assert assessment.requires_approval is False


@pytest.mark.parametrize("name", ["search_knowledge", "get_clinic_info", "list_services"])
def test_low_risk_tools_stay_low(name: str) -> None:
    assessment = assess_risk(TOOL_CATALOG[name], {})
    assert assessment.level == Risk.LOW
    assert assessment.rule_id == "base_low"
    assert assessment.requires_approval is False
