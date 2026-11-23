"""Application service bundle assembled by the composition root (T7)."""

from __future__ import annotations

from dataclasses import dataclass

from clinic_voice_agent.application.ports import (
    AppointmentRepository,
    ApprovalRepository,
    AttemptRepository,
    AuditLogPort,
    CallRepository,
    EvalRunRepository,
    PatientRepository,
    TicketRepository,
    TraceRepository,
)
from clinic_voice_agent.application.services.approvals import ApprovalService
from clinic_voice_agent.application.services.booking import BookingService
from clinic_voice_agent.application.services.calls import CallService
from clinic_voice_agent.application.services.handoff import HandoffService
from clinic_voice_agent.application.services.identity import IdentityService
from clinic_voice_agent.application.services.patients import PatientService
from clinic_voice_agent.application.services.privacy import PrivacyService
from clinic_voice_agent.application.services.scheduling import SchedulingService
from clinic_voice_agent.domain.clock import Clock


@dataclass(frozen=True, slots=True)
class ServiceBundle:
    """Every application service plus the repositories they share."""

    patients: PatientRepository
    appointments: AppointmentRepository
    tickets: TicketRepository
    approvals_repo: ApprovalRepository
    calls_repo: CallRepository
    traces: TraceRepository
    eval_runs: EvalRunRepository
    attempts: AttemptRepository
    audit: AuditLogPort
    clock: Clock
    identity: IdentityService
    scheduling: SchedulingService
    booking: BookingService
    registration: PatientService
    handoff: HandoffService
    approvals: ApprovalService
    calls: CallService
    privacy: PrivacyService
    allow_synthetic: bool = True


__all__ = ["ServiceBundle"]
