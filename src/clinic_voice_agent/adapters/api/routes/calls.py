"""Call history, live detail and operator ownership routes (T14)."""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import FileResponse

from clinic_voice_agent.adapters.api.deps import AuthDep, StateDep, WriteAuthDep
from clinic_voice_agent.adapters.api.schemas import (
    BlockedToolOut,
    CallDetailOut,
    CallIdentityOut,
    CallSummaryOut,
    CallTurnOut,
    TicketOut,
    TransferOut,
)
from clinic_voice_agent.application.agent import CallNotFound, CallSummary
from clinic_voice_agent.domain.models import CallRecord, CallTurnRecord
from clinic_voice_agent.domain.policy.tools import TOOL_CATALOG

#: Short utterances that answer a read-back but say nothing about the caller's
#: request. They must never become the call-list preview (T31, LP-5).
_BARE_CONFIRMATIONS = frozenset(
    {
        "si",
        "si senor",
        "si senora",
        "no",
        "ok",
        "okay",
        "correcto",
        "correcta",
        "claro",
        "de acuerdo",
        "listo",
        "perfecto",
        "aja",
        "entiendo",
        "dale",
        "gracias",
    }
)

_PHONE_SHAPE = re.compile(r"^\+?[0-9][0-9\s().-]{6,}$")


def identity_gated_tools() -> list[str]:
    """Return the verified-only tools in policy-catalogue order."""
    return [name for name, spec in TOOL_CATALOG.items() if spec.requires_verified]


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9 ]+", " ", plain).strip()


def _meaningful_text(text: str | None) -> bool:
    if not text or not text.strip():
        return False
    return _fold(text) not in _BARE_CONFIRMATIONS


def _last_text(turns: list[CallTurnRecord]) -> str | None:
    """Return the last meaningful utterance, skipping bare confirmations."""
    for turn in reversed(turns):
        if _meaningful_text(turn.text_redacted):
            return turn.text_redacted
    return None


def _duration_ms(state: StateDep, call: CallRecord) -> int | None:
    """Use the stored duration, or derive a live one from the server clock."""
    if call.duration_ms is not None:
        return call.duration_ms
    if call.started_at is None:
        return None
    reference = call.ended_at or state.clock.now()
    return max(0, int((reference - call.started_at).total_seconds() * 1000))


def _patient_name(state: StateDep, call: CallRecord) -> str | None:
    """Only a verified call may expose the patient name (P1, CLINIC.md §4)."""
    if not call.verified or not call.patient_id:
        return None
    patient = state.services.patients.get(call.patient_id)
    return patient.full_name if patient is not None else None


def _caller_hint(state: StateDep, call: CallRecord) -> str | None:
    """Explain why an unverified caller is shown as unknown (T31, LP-5)."""
    if call.verified:
        return None
    label = (call.caller_label or "").strip()
    if not _PHONE_SHAPE.match(label):
        return "phone_unavailable"
    return "phone_match" if state.services.patients.find_by_phone(label) else "phone_mismatch"


router = APIRouter(prefix="/calls", tags=["calls"])


def _p50(values: list[int]) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, -(-len(ordered) // 2) - 1)
    return ordered[index]


def _summary(state: StateDep, call: CallRecord) -> CallSummaryOut:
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
        duration_ms=_duration_ms(state, call),
        owner=call.owner,
        status=call.status,
        patient_id=call.patient_id,
        patient_name=_patient_name(state, call),
        verified=call.verified,
        caller_hint=_caller_hint(state, call),
        last_text=_last_text(turns),
        latency_p50_ms=_p50([int(value) for value in latencies]),
    )


def _turn(turn: CallTurnRecord, trace: object | None = None) -> CallTurnOut:
    trace_id = getattr(trace, "id", None) if trace is not None else None
    trace_turn = getattr(trace, "turn_idx", None) if trace is not None else None
    return CallTurnOut(
        idx=turn.idx,
        role=turn.role,
        source=turn.source,
        text=turn.text_redacted,
        interrupted=turn.interrupted,
        confidence=turn.confidence,
        started_ms=turn.started_ms,
        ended_ms=turn.ended_ms,
        endpoint_ms=turn.endpoint_ms,
        stt_ms=turn.stt_ms,
        llm_first_token_ms=turn.llm_first_token_ms,
        llm_total_ms=turn.llm_total_ms,
        tts_first_chunk_ms=turn.tts_first_chunk_ms,
        first_audio_ms=turn.first_audio_ms,
        decisions=[dict(item) for item in turn.decisions],
        trace_id=int(trace_id) if trace_id is not None else None,
        trace_turn=int(trace_turn) if trace_turn is not None else None,
    )


def _call_state(call: CallRecord, events: list[object]) -> str:
    value: str | None = None
    for event in events:
        if getattr(event, "type", "") == "call.state":
            data = getattr(event, "data", {}) or {}
            value = str(data.get("value", "")) or value
    if value:
        return value
    return "listening" if call.status == "active" else "ended"


def _identity(
    call: CallRecord, turns: list[CallTurnRecord], events: list[object]
) -> CallIdentityOut:
    status = "verified" if call.verified else "anonymous"
    attempts_left = 3
    failed_attempts = 0
    for event in events:
        if getattr(event, "type", "") != "identity.state":
            continue
        data = getattr(event, "data", {}) or {}
        if not call.verified:
            status = str(data.get("status", status)) or status
        failed_attempts = int(data.get("failed_attempts", failed_attempts) or 0)
        attempts_left = int(data.get("attempts_left", attempts_left) or attempts_left)

    attempted: set[str] = set()
    for turn in turns:
        for decision in turn.decisions:
            if decision.get("step") != "tool" or decision.get("status") != "needs_identity":
                continue
            tool = str(decision.get("tool", ""))
            if tool:
                attempted.add(tool)

    # Show the whole identity gate up front; mark the tools the caller actually
    # tried (T31, LP-6). The policy catalogue is the source of truth.
    blocked = (
        []
        if call.verified
        else [
            BlockedToolOut(
                tool=tool,
                reason="requires_identity",
                attempted=tool in attempted,
            )
            for tool in identity_gated_tools()
        ]
    )

    cedula_collected = call.verified or status in {
        "confirming_cedula",
        "collecting_dob",
        "confirming_dob",
    }
    cedula_match: bool | None
    if call.verified:
        cedula_match = True
    elif failed_attempts > 0 or status == "locked":
        cedula_match = False
    else:
        cedula_match = None
    return CallIdentityOut(
        status=status,
        attempts_left=max(0, attempts_left),
        cedula_requested=status != "anonymous" or bool(attempted),
        cedula_collected=cedula_collected,
        cedula_match=cedula_match,
        blocked_tools=blocked,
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
async def get_call(call_id: str, auth: AuthDep, state: StateDep) -> CallDetailOut:
    """Return one call with redacted turns, its ticket and recent events."""
    call = state.services.calls_repo.get(call_id)
    if call is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="call not found")
    tickets = state.services.tickets.list_for_call(call_id)
    ticket = tickets[-1] if tickets else None
    events = state.events.events(call_id=call_id)
    turns = state.services.calls_repo.list_turns(call_id)
    traces = state.services.traces.list_for_call(call_id)
    trace_by_agent: dict[int, object] = {}
    agent_index = 0
    for turn in turns:
        if turn.role != "agent":
            continue
        if agent_index < len(traces):
            trace_by_agent[turn.idx] = traces[agent_index]
        agent_index += 1
    recording_available = auth.user.role in {"clinician", "admin"} and bool(call.recording_path)
    return CallDetailOut(
        id=call.id,
        channel=call.channel,
        status=call.status,
        owner=call.owner,
        started_at=call.started_at,
        ended_at=call.ended_at,
        end_reason=call.end_reason,
        caller_label=call.caller_label,
        caller_hint=_caller_hint(state, call),
        patient_id=call.patient_id,
        patient_name=_patient_name(state, call),
        verified=call.verified,
        risk_score=call.risk_score,
        summary=call.summary,
        duration_ms=_duration_ms(state, call),
        state=_call_state(call, list(events)),
        recording_available=recording_available,
        identity=_identity(call, turns, list(events)),
        turns=[_turn(turn, trace_by_agent.get(turn.idx)) for turn in turns],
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
