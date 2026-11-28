"""Graph trace listing and detail (T14)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, status

from clinic_voice_agent.adapters.api.deps import AuthDep, StateDep
from clinic_voice_agent.adapters.api.schemas import TraceOut
from clinic_voice_agent.domain.models import TraceRecord

router = APIRouter(prefix="/traces", tags=["traces"])

_VOICE_STAGES = (
    ("endpoint", "endpoint_ms"),
    ("stt", "stt_ms"),
    ("llm", "llm_total_ms"),
    ("tts", "tts_first_chunk_ms"),
)
_VOICE_NAMES = frozenset(name for name, _ in _VOICE_STAGES)


def _voice_spans(record: TraceRecord, state: StateDep) -> list[dict[str, Any]]:
    """Build the voice waterfall from the turn latency when the trace lacks it."""
    existing = {
        str(span.get("name", "")).lower() for span in record.spans if isinstance(span, dict)
    }
    if existing & _VOICE_NAMES:
        return []
    turns = state.services.calls_repo.list_turns(record.call_id)
    agent_turns = [item for item in turns if item.role == "agent"]
    if record.turn_idx is None:
        turn = agent_turns[-1] if agent_turns else None
    elif 0 <= record.turn_idx < len(agent_turns):
        # The graph turn index is ordinal; call turns also store caller turns, so
        # the Nth agent turn is the matching latency row.
        turn = agent_turns[record.turn_idx]
    else:
        turn = None
    if turn is None:
        return []
    durations = {name: int(getattr(turn, field, 0) or 0) for name, field in _VOICE_STAGES}
    if not any(value > 0 for value in durations.values()):
        return []
    spans: list[dict[str, Any]] = []
    cursor = 0
    for name, _ in _VOICE_STAGES:
        duration = max(0, durations[name])
        end = cursor + duration
        data: dict[str, Any] = {}
        if name == "llm" and turn.llm_first_token_ms is not None:
            data["first_token_ms"] = int(turn.llm_first_token_ms)
        spans.append(
            {
                "name": name,
                "start_ms": cursor,
                "end_ms": end,
                "duration_ms": duration,
                "ok": True,
                "data": data,
            }
        )
        cursor = end
    return spans


def _out(record: TraceRecord, *, state: StateDep | None = None) -> TraceOut:
    spans = [dict(span) for span in record.spans]
    if state is not None:
        spans = [*_voice_spans(record, state), *spans]
    return TraceOut(
        id=record.id,
        call_id=record.call_id,
        started_at=record.started_at,
        duration_ms=record.duration_ms,
        model=record.model,
        turn_idx=record.turn_idx,
        tokens_in=record.tokens_in,
        tokens_out=record.tokens_out,
        spans=spans,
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
    return _out(record, state=state)


__all__ = ["router"]
