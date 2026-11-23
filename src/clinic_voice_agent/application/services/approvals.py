"""Human approval request/decision service (S10, D20, T7)."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Any

from clinic_voice_agent.application.ports import ApprovalRepository, AuditLogPort
from clinic_voice_agent.domain.clock import Clock
from clinic_voice_agent.domain.models import ApprovalRecord

APPROVAL_TTL = timedelta(minutes=15)


class ApprovalNotFound(Exception):
    """The approval id does not exist."""


class ApprovalError(Exception):
    """The decision is invalid for the approval's current state."""


class ApprovalService:
    """Persist approvals, decide them and expire overdue ones."""

    def __init__(
        self,
        approvals: ApprovalRepository,
        audit: AuditLogPort,
        clock: Clock,
    ) -> None:
        self._approvals = approvals
        self._audit = audit
        self._clock = clock

    def request(  # noqa: PLR0913 - documented keyword-only public API
        self,
        *,
        call_id: str,
        tool: str,
        args: Mapping[str, Any],
        human_text: str,
        risk: str,
        rule_id: str,
        now: datetime | None = None,
    ) -> ApprovalRecord:
        """Create a pending approval that expires after fifteen minutes."""
        reference = now or self._clock.now()
        approval = ApprovalRecord(
            id=self._approvals.next_id(),
            call_id=call_id,
            tool=tool,
            args_redacted=dict(args),
            human_text=human_text,
            risk=risk,
            rule_id=rule_id,
            status="pending",
            requested_at=reference,
            expires_at=reference + APPROVAL_TTL,
        )
        created = self._approvals.add(approval)
        self._audit.append(
            event="approval.requested",
            actor="clinic-voice",
            call_id=call_id,
            payload={
                "approval_id": created.id,
                "tool": created.tool,
                "risk": created.risk,
                "rule_id": created.rule_id,
            },
        )
        return created

    def decide(
        self,
        approval_id: str,
        *,
        decision: str,
        actor: str,
        reason: str | None = None,
        now: datetime | None = None,
    ) -> ApprovalRecord:
        """Approve or reject a pending approval; a rejection requires a reason."""
        reference = now or self._clock.now()
        current = self._approvals.get(approval_id)
        if current is None:
            raise ApprovalNotFound(approval_id)
        if current.status != "pending":
            raise ApprovalError(f"approval is {current.status}")
        if decision in {"reject", "rejected"} and not (reason or "").strip():
            raise ValueError("a rejection reason is required")
        decided = self._approvals.decide(
            approval_id,
            decision=decision,
            actor=actor,
            reason=reason,
            at=reference,
        )
        if decided is None:
            raise ApprovalNotFound(approval_id)
        self._audit.append(
            event="approval.decided",
            actor=actor,
            call_id=decided.call_id,
            payload={
                "approval_id": decided.id,
                "decision": decided.status,
                "reason": decided.decision_reason,
            },
        )
        return decided

    def expire_due(self, *, now: datetime | None = None) -> int:
        """Mark pending approvals past their expiry as expired."""
        reference = now or self._clock.now()
        count = self._approvals.expire_due(reference)
        if count:
            self._audit.append(
                event="approval.expired",
                actor="clinic-voice",
                call_id=None,
                payload={"expired": count},
            )
        return count


__all__ = ["APPROVAL_TTL", "ApprovalError", "ApprovalNotFound", "ApprovalService"]
