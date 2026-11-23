"""Admin operations used by Ajustes: seed and LOPDP erase (T19, S44)."""

from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from clinic_voice_agent.adapters.api.auth import AuthContext
from clinic_voice_agent.adapters.api.deps import StateDep, WriteAuthDep
from clinic_voice_agent.adapters.api.schemas import PrivacyEraseOut, SeedOut
from clinic_voice_agent.adapters.persistence.seed import seed_demo

router = APIRouter(tags=["admin"])


def admin_write(context: WriteAuthDep) -> AuthContext:
    """Require CSRF (WriteAuthDep) and the admin role for destructive actions."""
    if context.user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    return context


AdminDep = Annotated[AuthContext, Depends(admin_write)]


@router.post("/privacy/erase/{patient_id}", response_model=PrivacyEraseOut)
async def erase_patient(patient_id: str, context: AdminDep, state: StateDep) -> PrivacyEraseOut:
    """Anonymize P1-P3 data through the same service as ``privacy erase``."""
    erased = await asyncio.to_thread(
        state.services.privacy.erase, patient_id, actor=context.user.username
    )
    if not erased:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="patient not found")
    return PrivacyEraseOut(patient_id=patient_id)


@router.post("/admin/seed", response_model=SeedOut)
async def seed_data(context: AdminDep, state: StateDep) -> SeedOut:
    """Run the idempotent demo seed and audit the operation (admin only)."""
    report = await asyncio.to_thread(seed_demo, state.engine, state.clock)
    state.services.audit.append(
        event="data.seeded",
        actor=context.user.username,
        call_id=None,
        payload={
            "patients": report.patients,
            "appointments": report.appointments,
            "clinical_records": report.clinical_records,
            "source": "api",
        },
    )
    return SeedOut(
        patients=report.patients,
        appointments=report.appointments,
        minors=report.minors,
        clinical_records=report.clinical_records,
    )


__all__ = ["router"]
