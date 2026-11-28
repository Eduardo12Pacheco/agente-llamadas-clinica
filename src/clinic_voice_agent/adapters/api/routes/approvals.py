"""Human approval queue and decisions (D20, T14)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Query, status

from clinic_voice_agent.adapters.api.deps import AppState, AuthDep, StateDep, WriteAuthDep
from clinic_voice_agent.adapters.api.schemas import ApprovalDecisionRequest, ApprovalOut
from clinic_voice_agent.application.services.approvals import ApprovalError, ApprovalNotFound
from clinic_voice_agent.domain.clinic import PRACTITIONERS, SERVICES
from clinic_voice_agent.domain.clock import TZ
from clinic_voice_agent.domain.models import ApprovalRecord

router = APIRouter(prefix="/approvals", tags=["approvals"])

_SHORT_MONTHS = (
    "ene",
    "feb",
    "mar",
    "abr",
    "may",
    "jun",
    "jul",
    "ago",
    "sep",
    "oct",
    "nov",
    "dic",
)

_FALLBACK_ACTIONS = {
    "book_appointment": "Agendar una cita",
    "reschedule_appointment": "Reprogramar una cita",
    "cancel_appointment": "Cancelar una cita",
    "register_patient": "Registrar un paciente nuevo",
}


def _moment(value: Any) -> str:
    """Render one appointment moment as the short Spanish form (2 dic 08:00)."""
    if not isinstance(value, datetime):
        return ""
    local = value.astimezone(TZ) if value.tzinfo is not None else value.replace(tzinfo=TZ)
    return f"{local.day} {_SHORT_MONTHS[local.month - 1]} {local:%H:%M}"


def _service_label(code: str) -> str:
    service = SERVICES.get(code)
    if service is None:
        return ""
    return service.name.split(" (", 1)[0]


def _practitioner_label(practitioner_id: str) -> str:
    practitioner = PRACTITIONERS.get(practitioner_id)
    if practitioner is None:
        return ""
    return f"{practitioner.title} {practitioner.name}"


def _action_text(record: ApprovalRecord, *, state: AppState) -> str:
    """Build the short human action from the tool arguments (DESIGN §5.3)."""
    args = dict(record.args_redacted or {})
    appointment_id = str(args.get("appointment_id", ""))
    appointment = state.services.appointments.get(appointment_id) if appointment_id else None
    service_code = str(
        (appointment.service_code if appointment is not None else args.get("service")) or ""
    )
    practitioner_id = str(
        (appointment.practitioner_id if appointment is not None else args.get("practitioner_id"))
        or ""
    )
    service = _service_label(service_code)
    practitioner = _practitioner_label(practitioner_id)
    details = " — ".join(part for part in (service, practitioner) if part)
    suffix = f" — {details}" if details else ""

    if record.tool == "cancel_appointment":
        when = _moment(appointment.start_at if appointment is not None else args.get("start_at"))
        action = f"Cancelar cita del {when}" if when else "Cancelar una cita"
    elif record.tool == "reschedule_appointment":
        old = _moment(appointment.start_at if appointment is not None else args.get("old_start"))
        new = _moment(args.get("start_at"))
        if old and new:
            action = f"Reprogramar cita del {old} al {new}"
        elif old:
            action = f"Reprogramar cita del {old}"
        else:
            action = "Reprogramar una cita"
    elif record.tool == "book_appointment":
        when = _moment(args.get("start_at"))
        action = f"Agendar {service or 'una cita'}" + (f" el {when}" if when else "")
    else:
        fallback = _FALLBACK_ACTIONS.get(record.tool)
        return f"{fallback}{suffix}" if fallback is not None else record.human_text
    return f"{action}{suffix}"


def _out(record: ApprovalRecord, *, now: datetime, state: AppState) -> ApprovalOut:
    countdown = max(0, int((record.expires_at - now).total_seconds()))
    call = state.services.calls_repo.get(record.call_id)
    patient = (
        state.services.patients.get(call.patient_id)
        if call is not None and call.patient_id is not None
        else None
    )
    return ApprovalOut(
        id=record.id,
        call_id=record.call_id,
        tool=record.tool,
        action_text=_action_text(record, state=state),
        human_text=record.human_text,
        risk=record.risk,
        rule_id=record.rule_id,
        status=record.status,
        requested_at=record.requested_at,
        expires_at=record.expires_at,
        decided_by=record.decided_by,
        decided_at=record.decided_at,
        decision_reason=record.decision_reason,
        countdown_s=countdown if record.status == "pending" else None,
        patient_id=call.patient_id if call is not None else None,
        patient_name=patient.full_name if patient is not None else None,
        call_active=bool(call is not None and call.status == "active"),
    )


@router.get("", response_model=list[ApprovalOut])
async def list_approvals(
    state: StateDep,
    context: AuthDep,
    status_filter: str = Query(default="pending", alias="status"),
) -> list[ApprovalOut]:
    """List approvals, sorted by expiry; defaults to the pending queue."""
    del context
    now = state.clock.now()
    records = (
        state.services.approvals_repo.list_pending(now=now)
        if status_filter == "pending"
        else state.services.approvals_repo.list_all(status=status_filter)
    )
    return [_out(record, now=now, state=state) for record in records]


@router.post("/{approval_id}/decision", response_model=ApprovalOut)
async def decide(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    context: WriteAuthDep,
    state: StateDep,
) -> ApprovalOut:
    """Approve or reject one pending action; reject requires a reason."""
    approve = payload.decision == "approve"
    if not approve and not (payload.reason or "").strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="a reason is required to reject",
        )
    record = state.services.approvals_repo.get(approval_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="approval not found")
    agent = state.scenario_agents.get(record.call_id, state.agent)
    try:
        await agent.decide_approval(
            approval_id,
            approve,
            payload.reason,
            actor=context.user.username,
        )
    except ApprovalNotFound as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="approval not found"
        ) from error
    except ApprovalError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    updated = state.services.approvals_repo.get(approval_id)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="approval not found")
    state.events.emit(
        "approval.decided",
        updated.call_id,
        {"approval_id": updated.id, "status": updated.status},
    )
    return _out(updated, now=state.clock.now(), state=state)


__all__ = ["router"]
