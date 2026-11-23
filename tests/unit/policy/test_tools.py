"""Tests for the tool catalog and its risk policy (S8, S9, CLINIC.md section 6)."""

from __future__ import annotations

import pytest

from clinic_voice_agent.domain.models import Classification, Risk
from clinic_voice_agent.domain.policy.tools import (
    TOOL_CATALOG,
    TRUSTED_ARG_NAMES,
    max_result_classification,
)

EXPECTED_TOOLS = {
    "search_knowledge",
    "get_clinic_info",
    "list_services",
    "get_price",
    "find_available_slots",
    "verify_identity",
    "register_patient",
    "get_my_appointments",
    "book_appointment",
    "reschedule_appointment",
    "cancel_appointment",
    "request_human",
    "report_emergency",
}

READBACK_TOOLS = {
    "register_patient",
    "book_appointment",
    "reschedule_appointment",
    "cancel_appointment",
}


def test_catalog_has_exactly_the_thirteen_clinic_tools() -> None:
    assert set(TOOL_CATALOG) == EXPECTED_TOOLS
    assert len(TOOL_CATALOG) == 13


def test_only_the_four_write_flows_require_a_readback() -> None:
    assert {name for name, spec in TOOL_CATALOG.items() if spec.requires_readback} == READBACK_TOOLS


def test_no_tool_can_return_clinical_or_internal_data() -> None:
    for name, spec in TOOL_CATALOG.items():
        assert max_result_classification(spec) <= Classification.P2, name
        assert Classification.P3 not in spec.result_tags.values(), name
        assert Classification.P4 not in spec.result_tags.values(), name


def test_no_registered_tool_returns_p3() -> None:
    returning_p3 = {
        name
        for name, spec in TOOL_CATALOG.items()
        if any(tag >= Classification.P3 for tag in spec.result_tags.values())
    }
    assert returning_p3 == set()


def test_trusted_argument_names_are_the_documented_set() -> None:
    assert {"patient_id", "subject_patient_id", "actor", "clearance"} == TRUSTED_ARG_NAMES


def test_required_arguments_are_a_subset_of_declared_arguments() -> None:
    for name, spec in TOOL_CATALOG.items():
        assert spec.required_args <= spec.arg_names, name


def test_all_verify_requires_verified_except_registration_and_public_tools() -> None:
    verified = {name for name, spec in TOOL_CATALOG.items() if spec.requires_verified}
    assert verified == {
        "get_my_appointments",
        "book_appointment",
        "reschedule_appointment",
        "cancel_appointment",
    }


def test_verify_identity_is_rate_limited_to_three_per_minute() -> None:
    spec = TOOL_CATALOG["verify_identity"]
    assert spec.rate_limit is not None
    assert spec.rate_limit.max_calls == 3
    assert spec.rate_limit.window_s == 60


@pytest.mark.parametrize(
    ("name", "risk"),
    [
        ("search_knowledge", Risk.LOW),
        ("get_clinic_info", Risk.LOW),
        ("list_services", Risk.LOW),
        ("get_price", Risk.LOW),
        ("find_available_slots", Risk.LOW),
        ("verify_identity", Risk.LOW),
        ("register_patient", Risk.MEDIUM),
        ("get_my_appointments", Risk.MEDIUM),
        ("book_appointment", Risk.MEDIUM),
        ("reschedule_appointment", Risk.MEDIUM),
        ("cancel_appointment", Risk.MEDIUM),
        ("request_human", Risk.LOW),
        ("report_emergency", Risk.PRIORITY),
    ],
)
def test_base_risk_matches_the_clinic_policy(name: str, risk: Risk) -> None:
    assert TOOL_CATALOG[name].base_risk == risk


def test_max_result_classification_is_p0_for_an_empty_mapping() -> None:
    spec = TOOL_CATALOG["list_services"]
    assert max_result_classification(spec) <= Classification.P0


def test_repository_has_no_p3_returning_tool() -> None:
    denied = {"get_clinical_record", "get_allergies", "get_medical_history"}
    assert denied.isdisjoint(TOOL_CATALOG)
