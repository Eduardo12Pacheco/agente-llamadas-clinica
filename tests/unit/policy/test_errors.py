"""Tests for the typed policy errors."""

from __future__ import annotations

import pytest

from clinic_voice_agent.domain.policy.errors import (
    ArgumentValidationError,
    IdentityLockedError,
    PolicyError,
    ReadbackRequiredError,
    ToolBudgetExceededError,
    UnknownToolError,
    UntrustedArgumentError,
)

CASES = [
    (UnknownToolError, "unknown_tool"),
    (UntrustedArgumentError, "untrusted_arg"),
    (ToolBudgetExceededError, "rate_limited"),
    (ArgumentValidationError, "invalid_args"),
    (IdentityLockedError, "locked"),
    (ReadbackRequiredError, "needs_confirmation"),
]


@pytest.mark.parametrize(("exception", "reason_code"), CASES)
def test_errors_carry_their_reason_code(exception: type[PolicyError], reason_code: str) -> None:
    error = exception("boom")
    assert isinstance(error, PolicyError)
    assert error.reason_code == reason_code
    assert str(error) == "boom"


def test_reason_code_can_be_overridden() -> None:
    error = PolicyError("boom", reason_code="custom")
    assert error.reason_code == "custom"


def test_default_policy_reason_code() -> None:
    assert PolicyError("boom").reason_code == "policy_error"
