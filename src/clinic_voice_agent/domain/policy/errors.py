"""Typed errors raised by the deterministic policy layer.

Control-flow decisions travel as ``Decision`` values; these exceptions exist
for programming errors and for the application services that call the policy
primitives directly (identity, approvals, audit).
"""

from __future__ import annotations


class PolicyError(Exception):
    """Base class for policy-layer failures with a stable reason code."""

    reason_code = "policy_error"

    def __init__(self, message: str, *, reason_code: str | None = None) -> None:
        super().__init__(message)
        if reason_code is not None:
            self.reason_code = reason_code


class UnknownToolError(PolicyError):
    """The model asked for a tool that is not in the catalog."""

    reason_code = "unknown_tool"


class UntrustedArgumentError(PolicyError):
    """The model supplied an argument reserved for trusted application code."""

    reason_code = "untrusted_arg"


class ToolBudgetExceededError(PolicyError):
    """A per-turn or per-call tool budget was exhausted."""

    reason_code = "rate_limited"


class ArgumentValidationError(PolicyError):
    """A tool call carried malformed arguments."""

    reason_code = "invalid_args"


class IdentityLockedError(PolicyError):
    """The caller is locked out after repeated identity failures."""

    reason_code = "locked"


class ReadbackRequiredError(PolicyError):
    """A write tool was attempted without a matching read-back confirmation."""

    reason_code = "needs_confirmation"
