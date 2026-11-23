"""Append-only, hash-chained audit log (S13, D23).

Each row hash is ``sha256(prev_hash + canonical_json(row_without_hash))`` with
``canonical_json = json.dumps(..., sort_keys=True, separators=(",", ":"),
ensure_ascii=False)``. Appends run under a process lock inside
``BEGIN IMMEDIATE`` so concurrent writers cannot fork the chain.
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Mapping
from enum import StrEnum
from typing import Any, cast

from sqlalchemy import Engine, text

from clinic_voice_agent.domain.clock import Clock, SystemClock
from clinic_voice_agent.domain.models import AuditRow, ChainStatus
from clinic_voice_agent.domain.policy.redaction import redact

GENESIS_HASH = "0" * 64


class AuditEvent(StrEnum):
    """Enumerated audit event names (T5 contract; later tasks extend it)."""

    IDENTITY_VERIFIED = "identity.verified"
    IDENTITY_FAILED = "identity.failed"
    IDENTITY_LOCKED = "identity.locked"
    POLICY_TOOL_BLOCKED = "policy.tool_blocked"
    POLICY_UNTRUSTED_ARG = "policy.untrusted_arg"
    POLICY_UNKNOWN_ARG = "policy.unknown_arg"
    POLICY_BLOCKED_OUTPUT = "policy.blocked_output"
    POLICY_ALLOWED = "policy.allowed"
    POLICY_NEEDS_IDENTITY = "policy.needs_identity"
    POLICY_NEEDS_CONFIRMATION = "policy.needs_confirmation"
    POLICY_NEEDS_APPROVAL = "policy.needs_approval"
    POLICY_INVALID_ARGS = "policy.invalid_args"
    POLICY_RATE_LIMITED = "policy.rate_limited"
    POLICY_LOCKED = "policy.locked"
    GUARDRAIL_TRIGGERED = "guardrail.triggered"
    TOOL_EXECUTED = "tool.executed"
    TOOL_FAILED = "tool.failed"
    BOOKING_CREATED = "booking.created"
    BOOKING_RESCHEDULED = "booking.rescheduled"
    BOOKING_CANCELLED = "booking.cancelled"
    APPROVAL_REQUESTED = "approval.requested"
    APPROVAL_DECIDED = "approval.decided"
    APPROVAL_EXPIRED = "approval.expired"
    HANDOFF_CREATED = "handoff.created"
    CALL_STARTED = "call.started"
    CALL_ENDED = "call.ended"
    CALL_BARGE_IN = "call.barge_in"
    DTMF_IGNORED = "dtmf.ignored"
    SIP_CALL_OPENED = "sip.call_opened"
    SIP_PEER_REJECTED = "sip.peer_rejected"
    SIP_TRANSFER = "sip.transfer"
    CALL_RECORDING_STARTED = "call.recording_started"
    CALL_RECORDING_DECLINED = "call.recording_declined"
    PRIVACY_RECORDING_PURGED = "privacy.recording_purged"
    PRIVACY_RECORDING_ERASED = "privacy.recording_erased"
    RECORDING_ACCESSED = "recording.accessed"
    PRIVACY_ERASED = "privacy.erased"
    PATIENT_REGISTERED = "patient.registered"
    DATA_SEEDED = "data.seeded"
    SETTINGS_CHANGED = "settings.changed"
    USER_LOGIN = "user.login"
    USER_LOGIN_FAILED = "user.login_failed"


def canonical_json(value: Any) -> str:
    """Canonical JSON used by the hash chain."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, Mapping):
        return {str(key): _redact_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact_value(item) for item in value]
    return value


class SqliteAuditLog:
    """Concrete hash-chained audit log backed by SQLite."""

    def __init__(self, engine: Engine, *, clock: Clock | None = None) -> None:
        self._engine = engine
        self._clock = clock or SystemClock()
        self._lock = threading.Lock()

    def append(
        self,
        *,
        event: str,
        actor: str,
        call_id: str | None,
        payload: Mapping[str, Any],
    ) -> AuditRow:
        event_name = AuditEvent(event).value
        clean_payload = _redact_value(dict(payload))
        clean_payload = cast(dict[str, Any], clean_payload)
        with self._lock:
            raw = self._engine.raw_connection()
            try:
                raw.execute("BEGIN IMMEDIATE")
                last = raw.execute(
                    "SELECT seq, hash FROM audit_events ORDER BY seq DESC LIMIT 1"
                ).fetchone()
                seq = 1 if last is None else int(last[0]) + 1
                prev_hash = GENESIS_HASH if last is None else str(last[1])
                ts = self._clock.now()
                record: dict[str, Any] = {
                    "seq": seq,
                    "ts": ts.isoformat(),
                    "actor": actor,
                    "event": event_name,
                    "call_id": call_id,
                    "payload": clean_payload,
                    "prev_hash": prev_hash,
                }
                row_hash = hashlib.sha256(
                    (prev_hash + canonical_json(record)).encode("utf-8")
                ).hexdigest()
                raw.execute(
                    "INSERT INTO audit_events "
                    "(seq, ts, actor, event, call_id, payload, prev_hash, hash) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        seq,
                        record["ts"],
                        actor,
                        event_name,
                        call_id,
                        canonical_json(clean_payload),
                        prev_hash,
                        row_hash,
                    ),
                )
                raw.commit()
            except BaseException:
                raw.rollback()
                raise
            finally:
                raw.close()
        return AuditRow(
            seq=seq,
            ts=ts,
            actor=actor,
            event=event_name,
            call_id=call_id,
            payload=clean_payload,
            prev_hash=prev_hash,
            hash=row_hash,
        )

    def verify(self) -> ChainStatus:
        with self._engine.connect() as connection:
            rows = connection.execute(
                text(
                    "SELECT seq, ts, actor, event, call_id, payload, prev_hash, hash "
                    "FROM audit_events ORDER BY seq"
                )
            ).all()
        total = len(rows)
        prev_hash = GENESIS_HASH
        for raw_row in rows:
            seq = int(raw_row.seq)
            payload = json.loads(raw_row.payload)
            record = {
                "seq": seq,
                "ts": raw_row.ts,
                "actor": raw_row.actor,
                "event": raw_row.event,
                "call_id": raw_row.call_id,
                "payload": payload,
                "prev_hash": prev_hash,
            }
            expected = hashlib.sha256(
                (prev_hash + canonical_json(record)).encode("utf-8")
            ).hexdigest()
            if raw_row.prev_hash != prev_hash or raw_row.hash != expected:
                return ChainStatus(ok=False, count=total, first_bad_seq=seq)
            prev_hash = raw_row.hash
        return ChainStatus(ok=True, count=total, first_bad_seq=None)
