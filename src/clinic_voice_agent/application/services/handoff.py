"""Human handoff tickets (S12, T7)."""

from __future__ import annotations

from datetime import datetime

from clinic_voice_agent.application.ports import AuditLogPort, TicketRepository
from clinic_voice_agent.domain.clock import Clock
from clinic_voice_agent.domain.models import TicketRecord

PRIORITIES = frozenset({"normal", "urgent"})


class HandoffError(Exception):
    """Invalid handoff request."""


class HandoffService:
    """Create and audit operator tickets; the UI takes over from here."""

    def __init__(self, tickets: TicketRepository, audit: AuditLogPort, clock: Clock) -> None:
        self._tickets = tickets
        self._audit = audit
        self._clock = clock

    def create_ticket(
        self,
        *,
        call_id: str,
        reason: str,
        priority: str = "normal",
        summary: str | None = None,
        now: datetime | None = None,
    ) -> TicketRecord:
        """Create an open ticket for ``call_id``."""
        if priority not in PRIORITIES:
            raise HandoffError(f"invalid priority: {priority!r}")
        reference = now or self._clock.now()
        ticket = TicketRecord(
            id=self._tickets.next_id(),
            call_id=call_id,
            reason=reason,
            priority=priority,
            status="open",
            created_at=reference,
            summary=summary or "Sin resumen disponible.",
        )
        created = self._tickets.add(ticket)
        self._audit.append(
            event="handoff.created",
            actor="clinic-voice",
            call_id=call_id,
            payload={
                "ticket_id": created.id,
                "reason": created.reason,
                "priority": created.priority,
            },
        )
        return created


__all__ = ["HandoffError", "HandoffService"]
