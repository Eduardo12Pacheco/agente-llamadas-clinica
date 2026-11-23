"""Graph trace listing and detail (T14)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, status

from clinic_voice_agent.adapters.api.deps import AuthDep, StateDep
from clinic_voice_agent.adapters.api.schemas import TraceOut
from clinic_voice_agent.domain.models import TraceRecord

router = APIRouter(prefix="/traces", tags=["traces"])


def _out(record: TraceRecord) -> TraceOut:
    return TraceOut(
        id=record.id,
        call_id=record.call_id,
        started_at=record.started_at,
        duration_ms=record.duration_ms,
        model=record.model,
        turn_idx=record.turn_idx,
        tokens_in=record.tokens_in,
        tokens_out=record.tokens_out,
        spans=[dict(span) for span in record.spans],
    )


@router.get("", response_model=list[TraceOut])
async def list_traces(
    state: StateDep,
    context: AuthDep,
    call_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[TraceOut]:
    """List trace runs, newest first, optionally for one call."""
    del context
    if call_id:
        return [_out(record) for record in state.services.traces.list_for_call(call_id)]
    return [_out(record) for record in state.services.traces.list_all(limit=limit)]


@router.get("/{trace_id}", response_model=TraceOut)
async def get_trace(trace_id: int, state: StateDep, context: AuthDep) -> TraceOut:
    """Return one trace with its redacted spans."""
    del context
    record = state.services.traces.get(trace_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="trace not found")
    return _out(record)


__all__ = ["router"]
