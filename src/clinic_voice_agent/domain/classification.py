"""Classification-aware field filtering (S8, CLINIC.md section 4)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from clinic_voice_agent.domain.models import Classification


def strip_above(
    data: Mapping[str, Any],
    tags: Mapping[str, Classification],
    clearance: Classification,
) -> dict[str, Any]:
    """Return a copy of ``data`` without fields above ``clearance``.

    Tags use dotted paths for nested values (``"patient.cedula"``). Unknown
    fields are dropped: the filter is deny-by-default, so a missing tag can
    never leak a value by accident.
    """
    return _strip_mapping(data, tags, clearance, prefix="")


def _strip_mapping(
    data: Mapping[str, Any],
    tags: Mapping[str, Classification],
    clearance: Classification,
    *,
    prefix: str,
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in data.items():
        path = f"{prefix}{key}"
        if isinstance(value, Mapping):
            nested = _strip_mapping(value, tags, clearance, prefix=f"{path}.")
            if nested:
                result[str(key)] = nested
            continue
        tag = tags.get(path)
        if tag is not None and tag <= clearance:
            result[str(key)] = value
    return result


def max_classification(tags: Mapping[str, Classification]) -> Classification:
    """Return the most restrictive classification in ``tags`` (P0 if empty)."""
    return max(tags.values(), default=Classification.P0)


class ClearanceLevel:
    """Session clearance derived from identity verification."""

    ANONYMOUS = Classification.P0
    VERIFIED = Classification.P2

    @classmethod
    def anonymous(cls) -> Classification:
        """Clearance for an unverified caller: public data only."""
        return cls.ANONYMOUS

    @classmethod
    def verified(cls) -> Classification:
        """Clearance for a verified caller: public, contact and appointment data."""
        return cls.VERIFIED

    @classmethod
    def of(cls, *, verified: bool) -> Classification:
        """Return the clearance for a verification flag."""
        return cls.VERIFIED if verified else cls.ANONYMOUS
