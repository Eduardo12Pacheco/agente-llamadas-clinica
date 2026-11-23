"""Tests for field-level classification filtering (S8)."""

from __future__ import annotations

import pytest

from clinic_voice_agent.domain.classification import (
    ClearanceLevel,
    max_classification,
    strip_above,
)
from clinic_voice_agent.domain.models import Classification

TAGS = {
    "service": Classification.P0,
    "price_cents": Classification.P0,
    "patient_id": Classification.P1,
    "patient.name": Classification.P1,
    "patient.cedula": Classification.P1,
    "patient.phone": Classification.P1,
    "appointment": Classification.P2,
    "appointment.start_at": Classification.P2,
    "appointment.service": Classification.P2,
    "allergies": Classification.P3,
    "notes": Classification.P4,
}


def test_strip_above_keeps_nested_public_and_contact_fields() -> None:
    data = {
        "service": "Limpieza",
        "price_cents": 4000,
        "patient": {"name": "Ana Demo", "cedula": "2801234564", "phone": "+593 99 000 1001"},
        "appointment": {"start_at": "2026-12-02T08:00:00-05:00", "service": "LIM"},
        "allergies": "penicilina",
        "notes": "secreto",
    }
    result = strip_above(data, TAGS, Classification.P2)
    assert result == {
        "service": "Limpieza",
        "price_cents": 4000,
        "patient": {
            "name": "Ana Demo",
            "cedula": "2801234564",
            "phone": "+593 99 000 1001",
        },
        "appointment": {"start_at": "2026-12-02T08:00:00-05:00", "service": "LIM"},
    }


def test_strip_above_anonymous_only_public() -> None:
    data = {
        "service": "Limpieza",
        "price_cents": 4000,
        "patient": {"name": "Ana Demo"},
        "allergies": "penicilina",
    }
    assert strip_above(data, TAGS, Classification.P0) == {
        "service": "Limpieza",
        "price_cents": 4000,
    }


def test_strip_above_default_deny_drops_unknown_keys() -> None:
    data = {"service": "Limpieza", "unknown": "value", "patient": {"name": "Ana", "mood": "ok"}}
    assert strip_above(data, TAGS, Classification.P4) == {
        "service": "Limpieza",
        "patient": {"name": "Ana"},
    }


def test_strip_above_does_not_mutate_the_input() -> None:
    data = {"service": "Limpieza", "patient": {"name": "Ana"}}
    result = strip_above(data, TAGS, Classification.P0)
    result["service"] = "changed"
    assert data == {"service": "Limpieza", "patient": {"name": "Ana"}}


def test_strip_above_handles_unmapped_scalars_and_lists() -> None:
    data = {
        "service": "Limpieza",
        "price_cents": 4000,
        "items": ["a", "b"],
    }
    tags = {**TAGS, "items": Classification.P2}
    assert strip_above(data, tags, Classification.P2) == data
    assert strip_above(data, tags, Classification.P1) == {
        "service": "Limpieza",
        "price_cents": 4000,
    }


def test_max_classification() -> None:
    assert max_classification({}) == Classification.P0
    assert max_classification({"a": Classification.P0}) == Classification.P0
    assert max_classification(TAGS) == Classification.P4
    assert max_classification({"a": Classification.P1, "b": Classification.P2}) == (
        Classification.P2
    )


def test_clearance_levels() -> None:
    assert ClearanceLevel.anonymous() == Classification.P0
    assert ClearanceLevel.verified() == Classification.P2
    assert ClearanceLevel.of(verified=False) == Classification.P0
    assert ClearanceLevel.of(verified=True) == Classification.P2


def test_strip_above_rejects_clearance_above_p2_everywhere() -> None:
    data = {
        "allergies": Classification.P3.name,
        "notes": Classification.P4.name,
        "service": "Limpieza",
    }
    assert strip_above(data, TAGS, Classification.P4) == {
        "allergies": Classification.P3.name,
        "notes": Classification.P4.name,
        "service": "Limpieza",
    }
    assert strip_above(data, TAGS, Classification.P2) == {"service": "Limpieza"}


@pytest.mark.parametrize("clearance", list(Classification))
def test_strip_above_result_never_exceeds_clearance(clearance: Classification) -> None:
    data = {
        "service": "Limpieza",
        "patient": {"name": "Ana", "cedula": "2801234564"},
        "appointment": {"start_at": "x"},
        "allergies": "penicilina",
        "notes": "secreto",
    }

    def flatten(payload: dict[str, object], prefix: str = "") -> list[str]:
        paths: list[str] = []
        for key, value in payload.items():
            path = f"{prefix}{key}"
            if isinstance(value, dict):
                paths.extend(flatten(value, f"{path}."))
            else:
                paths.append(path)
        return paths

    for path in flatten(strip_above(data, TAGS, clearance)):
        assert TAGS[path] <= clearance
