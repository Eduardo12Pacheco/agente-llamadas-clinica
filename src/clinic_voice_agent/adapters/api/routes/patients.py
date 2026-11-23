"""Patient detail with a role-gated clinical section (P1/P2/P3, T14)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from clinic_voice_agent.adapters.api.deps import AuthDep, StateDep
from clinic_voice_agent.adapters.api.schemas import ClinicalOut, PatientDetailOut
from clinic_voice_agent.adapters.persistence.db import session_scope
from clinic_voice_agent.adapters.persistence.models import ClinicalRecord

P3_ROLES = frozenset({"clinician", "admin"})

router = APIRouter(prefix="/patients", tags=["patients"])


@router.get("/{patient_id}", response_model=PatientDetailOut)
async def get_patient(
    patient_id: str,
    context: AuthDep,
    state: StateDep,
    include: str | None = Query(default=None, description="Set to 'clinical' for P3 fields."),
) -> PatientDetailOut:
    """Return P0-P2 patient fields; P3 only for clinician/admin."""
    patient = state.services.patients.get(patient_id)
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="patient not found")
    clinical: ClinicalOut | None = None
    if include == "clinical":
        if context.user.role not in P3_ROLES:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
        with session_scope(state.engine) as session:
            row = session.scalars(
                select(ClinicalRecord).where(ClinicalRecord.patient_id == patient_id)
            ).one_or_none()
        if row is not None:
            clinical = ClinicalOut(
                allergies=row.allergies,
                treatment_plan=row.treatment_plan,
                notes=row.notes,
                last_diagnosis=row.last_diagnosis,
            )
    return PatientDetailOut(
        id=patient.id,
        full_name=patient.full_name,
        cedula=patient.cedula,
        birth_date=patient.birth_date.isoformat(),
        sex=patient.sex,
        phone=patient.phone,
        email=patient.email,
        preferred_branch=patient.preferred_branch,
        insurer=patient.insurer,
        guardian_id=patient.guardian_id,
        clinical=clinical,
    )


__all__ = ["router"]
