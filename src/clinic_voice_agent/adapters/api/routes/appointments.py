"""Read-only appointments for the operator agenda (T14)."""

from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Query

from clinic_voice_agent.adapters.api.deps import AuthDep, StateDep
from clinic_voice_agent.adapters.api.schemas import AppointmentOut

router = APIRouter(prefix="/appointments", tags=["appointments"])


@router.get("", response_model=list[AppointmentOut])
async def list_appointments(
    state: StateDep,
    context: AuthDep,
    from_dt: datetime | None = Query(default=None, alias="from"),
    to_dt: datetime | None = Query(default=None, alias="to"),
    branch: str | None = None,
    practitioner: str | None = None,
) -> list[AppointmentOut]:
    """List P2 appointment fields in a date range (operators only)."""
    del context
    now = state.clock.now()
    start = from_dt or now
    end = to_dt or (now + timedelta(days=14))
    rows = state.services.appointments.list_range(
        start, end, branch=branch, practitioner_id=practitioner
    )
    names: dict[str, str] = {}
    items: list[AppointmentOut] = []
    for row in rows:
        if row.patient_id not in names:
            patient = state.services.patients.get(row.patient_id)
            names[row.patient_id] = patient.full_name if patient is not None else row.patient_id
        items.append(
            AppointmentOut(
                id=row.id,
                patient_id=row.patient_id,
                patient_name=names[row.patient_id],
                service_code=row.service_code,
                practitioner_id=row.practitioner_id,
                branch=row.branch,
                start_at=row.start_at,
                end_at=row.end_at,
                status=row.status,
                created_by_call_id=row.created_by_call_id,
            )
        )
    return items


__all__ = ["router"]
