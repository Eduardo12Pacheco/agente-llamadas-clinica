"""Audit chain listing, verification and CSV export (S13, T14)."""

from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Query, Response
from sqlalchemy import select

from clinic_voice_agent.adapters.api.deps import AuthDep, StateDep
from clinic_voice_agent.adapters.api.schemas import AuditRowOut, ChainStatusOut
from clinic_voice_agent.adapters.persistence.db import session_scope
from clinic_voice_agent.adapters.persistence.models import AuditEventRow

router = APIRouter(prefix="/audit", tags=["audit"])


def _row(row: AuditEventRow) -> AuditRowOut:
    return AuditRowOut(
        seq=row.seq,
        ts=row.ts,
        actor=row.actor,
        event=row.event,
        call_id=row.call_id,
        hash=row.hash,
        hash_short=row.hash[:8],
        payload=dict(row.payload or {}),
    )


@router.get("", response_model=list[AuditRowOut])
async def list_audit(
    state: StateDep,
    context: AuthDep,
    event: str | None = None,
    actor: str | None = None,
    call_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=1000),
) -> list[AuditRowOut]:
    """List audit rows newest first, with optional filters."""
    del context
    statement = select(AuditEventRow)
    if event:
        statement = statement.where(AuditEventRow.event == event)
    if actor:
        statement = statement.where(AuditEventRow.actor == actor)
    if call_id:
        statement = statement.where(AuditEventRow.call_id == call_id)
    statement = statement.order_by(AuditEventRow.seq.desc()).limit(limit)
    with session_scope(state.engine) as session:
        rows = list(session.scalars(statement))
    return [_row(row) for row in rows]


@router.get("/verify", response_model=ChainStatusOut)
async def verify_audit(state: StateDep, context: AuthDep) -> ChainStatusOut:
    """Recompute the hash chain and report the first bad sequence."""
    del context
    status = state.services.audit.verify()
    return ChainStatusOut(ok=status.ok, count=status.count, first_bad_seq=status.first_bad_seq)


@router.get("/export.csv")
async def export_audit(state: StateDep, context: AuthDep) -> Response:
    """Export the audit log as CSV (operators only)."""
    del context
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["seq", "ts", "actor", "event", "call_id", "hash"])
    with session_scope(state.engine) as session:
        rows = session.scalars(select(AuditEventRow).order_by(AuditEventRow.seq))
        for row in rows:
            writer.writerow(
                [row.seq, row.ts.isoformat(), row.actor, row.event, row.call_id, row.hash]
            )
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="audit.csv"'},
    )


__all__ = ["router"]
