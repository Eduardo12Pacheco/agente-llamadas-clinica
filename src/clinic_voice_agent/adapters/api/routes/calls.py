"""Call history, live detail and operator ownership routes (T14)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import FileResponse

from clinic_voice_agent.adapters.api.deps import AuthDep, StateDep, WriteAuthDep
from clinic_voice_agent.adapters.api.schemas import (
    CallDetailOut,
    CallSummaryOut,
    CallTurnOut,
    TicketOut,
    TransferOut,
)
from clinic_voice_agent.application.agent import CallNotFound, CallSummary
from clinic_voice_agent.domain.models import CallRecord, CallTurnRecord

router = APIRouter(prefix="/calls", tags=["calls"])


def _p50(values: list[int]) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, -(-len(ordered) // 2) - 1)
    return ordered[index]


def _last_text(turns: list[CallTurnRecord]) -> str | None:
    for turn in reversed(turns):
        if turn.text_redacted:
            return turn.text_redacted
    return None


def _summary(state: StateDep, call: CallRecord) -> CallSummaryOut:
    patient = state.services.patients.get(call.patient_id) if call.patient_id else None
    turns = state.services.calls_repo.list_turns(call.id)
    latencies = [
        turn.first_audio_ms
        for turn in turns
        if turn.role == "agent" and turn.first_audio_ms is not None
    ]
    return CallSummaryOut(
        id=call.id,
        channel=call.channel,
        started_at=call.started_at,
        duration_ms=call.duration_ms,
        owner=call.owner,
        status=call.status,
        patient_id=call.patient_id,
        patient_name=patient.full_name if patient is not None else None,
        verified=call.verified,
        last_text=_last_text(turns),
        latency_p50_ms=_p50([int(value) for value in latencies]),
    )


def _turn(turn: CallTurnRecord) -> CallTurnOut:
    return CallTurnOut(
        idx=turn.idx,
        role=turn.role,
        source=turn.source,
        text=turn.text_redacted,
        interrupted=turn.interrupted,
        confidence=turn.confidence,
        endpoint_ms=turn.endpoint_ms,
        stt_ms=turn.stt_ms,
        llm_first_token_ms=turn.llm_first_token_ms,
        llm_total_ms=turn.llm_total_ms,
        tts_first_chunk_ms=turn.tts_first_chunk_ms,
        first_audio_ms=turn.first_audio_ms,
    )


@router.get("", response_model=list[CallSummaryOut])
async def list_calls(
    state: StateDep,
    status_filter: str | None = Query(default=None, alias="status"),
    owner: str | None = None,
    q: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    before: datetime | None = None,
) -> list[CallSummaryOut]:
    """List calls, newest first, with an optional text/patient filter."""
    calls = state.services.calls_repo.list(
        status=status_filter, owner=owner, limit=limit, before=before
    )
    items = [_summary(state, call) for call in calls]
    if q:
        needle = q.casefold()
        items = [
            item
            for item in items
            if needle in (item.patient_name or "").casefold()
            or needle in (item.last_text or "").casefold()
            or needle in item.id.casefold()
        ]
    return items


@router.get("/{call_id}", response_model=CallDetailOut)
async def get_call(call_id: str, state: StateDep) -> CallDetailOut:
    """Return one call with redacted turns, its ticket and recent events."""
    call = state.services.calls_repo.get(call_id)
    if call is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="call not found")
    tickets = state.services.tickets.list_for_call(call_id)
    ticket = tickets[-1] if tickets else None
    events = state.events.events(call_id=call_id)
    return CallDetailOut(
        id=call.id,
        channel=call.channel,
        status=call.status,
        owner=call.owner,
        started_at=call.started_at,
        ended_at=call.ended_at,
        end_reason=call.end_reason,
        caller_label=call.caller_label,
        patient_id=call.patient_id,
        verified=call.verified,
        risk_score=call.risk_score,
        summary=call.summary,
        duration_ms=call.duration_ms,
        turns=[_turn(turn) for turn in state.services.calls_repo.list_turns(call_id)],
        ticket=(
            TicketOut(
                id=ticket.id,
                reason=ticket.reason,
                priority=ticket.priority,
                status=ticket.status,
                summary=ticket.summary,
                created_at=ticket.created_at,
            )
            if ticket is not None
            else None
        ),
        events=[
            {"id": event.id, "ts": event.ts.isoformat(), "type": event.type}
            for event in events[-50:]
        ],
    )


@router.get("/{call_id}/recording")
async def get_recording(call_id: str, auth: AuthDep, state: StateDep) -> FileResponse:
    """Serve a recording only to clinician/admin (P3, D21)."""
    if auth.user.role not in {"clinician", "admin"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    call = state.services.calls_repo.get(call_id)
    if call is None or not call.recording_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="recording not available")
    root = state.settings.recordings_dir.resolve()
    path = (root / Path(call.recording_path).name).resolve()
    if path.parent != root or not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="recording not available")
    state.services.audit.append(
        event="recording.accessed",
        actor=auth.user.username,
        call_id=call_id,
        payload={"file": path.name},
    )
    return FileResponse(path, media_type="audio/wav", filename=path.name)


@router.post("/{call_id}/takeover", response_model=TransferOut)
async def takeover(call_id: str, context: WriteAuthDep, state: StateDep) -> TransferOut:
    """Give the call to a human operator and request the SIP transfer."""
    del context
    call = state.services.calls_repo.get(call_id)
    if call is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="call not found")
    state.services.calls_repo.update(call_id, owner="human")
    state.events.emit("call.owner", call_id, {"owner": "human"})
    return TransferOut(transferred=False)


@router.post("/{call_id}/return-to-agent", response_model=TransferOut)
async def return_to_agent(call_id: str, context: WriteAuthDep, state: StateDep) -> TransferOut:
    """Return ownership of the call to the bot."""
    del context
    if state.services.calls_repo.get(call_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="call not found")
    state.services.calls_repo.update(call_id, owner="bot")
    state.events.emit("call.owner", call_id, {"owner": "bot"})
    return TransferOut(transferred=False)


@router.post("/{call_id}/hangup", response_model=CallSummary)
async def hangup(call_id: str, context: WriteAuthDep, state: StateDep) -> CallSummary:
    """End a live call from the operator console."""
    del context
    if state.services.calls_repo.get(call_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="call not found")
    try:
        return await state.agent.end_call(call_id, reason="operator_hangup")
    except CallNotFound:
        ended = state.services.calls.end(call_id, reason="operator_hangup")
        return CallSummary(
            call_id=call_id,
            duration_ms=ended.duration_ms or 0,
            end_reason="operator_hangup",
            summary=ended.summary or "",
        )


__all__ = ["router"]
