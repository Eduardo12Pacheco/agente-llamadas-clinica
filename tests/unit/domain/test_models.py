"""Tests for the domain enums shared by every layer."""

from __future__ import annotations

import pytest

from clinic_voice_agent.domain.models import (
    CallEndReason,
    CallOwner,
    ChannelKind,
    Classification,
    Risk,
    Role,
    TurnSource,
)


def test_classification_is_ordered_and_labelled() -> None:
    assert [level.value for level in Classification] == [0, 1, 2, 3, 4]
    assert [level.label for level in Classification] == ["P0", "P1", "P2", "P3", "P4"]
    assert Classification.P0 < Classification.P2 < Classification.P4
    assert int(Classification.P3) == 3


def test_risk_values_match_the_policy_vocabulary() -> None:
    assert {risk.value for risk in Risk} == {"low", "medium", "high", "priority"}
    assert Risk("high") is Risk.HIGH


def test_role_values_match_clinic_dot_md() -> None:
    assert {role.value for role in Role} == {"recepcion", "clinician", "admin"}


def test_channel_kinds_are_exactly_the_supported_channels() -> None:
    assert {channel.value for channel in ChannelKind} == {
        "browser",
        "sip",
        "twilio",
        "mic",
        "wav",
        "text",
        "scripted",
    }


def test_turn_sources() -> None:
    assert {source.value for source in TurnSource} == {"speech", "dtmf", "text"}


def test_call_owners() -> None:
    assert {owner.value for owner in CallOwner} == {"bot", "human", "closed"}


def test_call_end_reasons() -> None:
    assert {reason.value for reason in CallEndReason} == {
        "hangup",
        "silence_timeout",
        "max_duration",
        "handoff",
        "transferred",
        "error",
        "goodbye",
    }


def test_unknown_enum_value_raises() -> None:
    with pytest.raises(ValueError, match="critical"):
        Risk("critical")
