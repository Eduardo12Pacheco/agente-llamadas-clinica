"""Human approval queue and decisions (D20, T14)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, HTTPException, Query, status

from clinic_voice_agent.adapters.api.deps import AppState, AuthDep, StateDep, WriteAuthDep
from clinic_voice_agent.adapters.api.schemas import ApprovalDecisionRequest, ApprovalOut
from clinic_voice_agent.application.services.approvals import ApprovalError, ApprovalNotFound
from clinic_voice_agent.domain.models import ApprovalRecord

router = APIRouter(prefix="/approvals", tags=["approvals"])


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
