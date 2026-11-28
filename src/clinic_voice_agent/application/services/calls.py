"""Call lifecycle, turns and post-call summary storage (S12, S29, T7)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from clinic_voice_agent.application.ports import AuditLogPort, CallRepository
from clinic_voice_agent.domain.clock import Clock
from clinic_voice_agent.domain.models import CallRecord, CallTurnRecord
from clinic_voice_agent.domain.policy.redaction import redact


class CallService:
    """Start/end calls, append redacted turns and attach summaries."""

    def __init__(self, calls: CallRepository, audit: AuditLogPort, clock: Clock) -> None:
        self._calls = calls
        self._audit = audit
        self._clock = clock

    def start(
        self,
        *,
        call_id: str,
        channel: str,
        caller_label: str | None = None,
        now: datetime | None = None,
    ) -> CallRecord:
        """Create an active call owned by the bot."""
        reference = now or self._clock.now()
        call = CallRecord(
            id=call_id,
            channel=channel,
            status="active",
            owner="bot",
            started_at=reference,
            thread_id=call_id,
            caller_label=caller_label,
        )
        created = self._calls.create(call)
        self._audit.append(
            event="call.started",
            actor="clinic-voice",
            call_id=call_id,
            payload={"channel": channel},
        )
        return created

    def end(self, call_id: str, *, reason: str, now: datetime | None = None) -> CallRecord:
        """Close a call and store its duration."""
        reference = now or self._clock.now()
        call = self._calls.get(call_id)
        duration_ms = None
        if call is not None:
            duration_ms = max(0, int((reference - call.started_at).total_seconds() * 1000))
        self._calls.update(
            call_id,
            status="ended",
            owner="closed",
            ended_at=reference,
            end_reason=reason,
            duration_ms=duration_ms,
        )
        self._audit.append(
            event="call.ended",
            actor="clinic-voice",
            call_id=call_id,
            payload={"reason": reason, "duration_ms": duration_ms},
        )
        updated = self._calls.get(call_id)
        if updated is None:
            raise LookupError(call_id)
        return updated

    def append_turn(  # noqa: PLR0913 - latency fields mirror the DB row
        self,
        *,
        call_id: str,
        idx: int,
        role: str,
        source: str,
        text: str,
        started_ms: int | None = None,
        ended_ms: int | None = None,
        stt_ms: int | None = None,
        endpoint_ms: int | None = None,
        llm_first_token_ms: int | None = None,
        llm_total_ms: int | None = None,
        tts_first_chunk_ms: int | None = None,
        first_audio_ms: int | None = None,
        interrupted: bool = False,
        confidence: float | None = None,
        decisions: Sequence[Mapping[str, Any]] | None = None,
    ) -> CallTurnRecord:
        """Append a turn; the raw text stays in the business DB, the view is redacted."""
        turn = CallTurnRecord(
            call_id=call_id,
            idx=idx,
            role=role,
            source=source,
            text=text,
            text_redacted=redact(text),
            started_ms=started_ms,
            ended_ms=ended_ms,
            stt_ms=stt_ms,
            endpoint_ms=endpoint_ms,
            llm_first_token_ms=llm_first_token_ms,
            llm_total_ms=llm_total_ms,
            tts_first_chunk_ms=tts_first_chunk_ms,
            first_audio_ms=first_audio_ms,
            interrupted=interrupted,
            confidence=confidence,
            decisions=tuple(dict(item) for item in (decisions or ())),
        )
        return self._calls.append_turn(turn)

    def update_turn_latency(self, call_id: str, *, idx: int, values: Mapping[str, int]) -> bool:
        """Store D12 latency fields on one existing turn row."""
        mapping = {str(key): int(value) for key, value in values.items()}
        return self._calls.update_turn_latency(call_id, idx=idx, values=mapping)

    def attach_summary(self, call_id: str, summary: str) -> bool:
        """Store the post-call summary on the call row."""
        return self._calls.update(call_id, summary=summary)

    def mark_verified(self, call_id: str, *, patient_id: str) -> bool:
        """Remember the verified patient on the call row (P1/P2 only)."""
        return self._calls.update(call_id, patient_id=patient_id, verified=True)

    def mark_progress(self, call_id: str, *, owner: str, risk_score: int) -> bool:
        """Persist the live owner and risk score of the call (T9)."""
        return self._calls.update(call_id, owner=owner, risk_score=max(0, risk_score))


__all__ = ["CallService"]
