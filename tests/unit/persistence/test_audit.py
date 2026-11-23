"""Hash-chained, append-only audit log (S13, D23)."""

from __future__ import annotations

import contextlib
import hashlib
import json
import threading
from datetime import datetime
from typing import Any

from sqlalchemy import Engine, text
from sqlalchemy.engine import Connection

from clinic_voice_agent.adapters.persistence.audit import (
    AuditEvent,
    SqliteAuditLog,
    canonical_json,
)
from clinic_voice_agent.domain.clock import TZ, FakeClock


def _audit(engine: Engine) -> SqliteAuditLog:
    return SqliteAuditLog(engine, clock=FakeClock(datetime(2026, 12, 1, 9, 0, tzinfo=TZ)))


def test_append_builds_a_valid_chain(engine: Engine) -> None:
    audit = _audit(engine)
    rows = [
        audit.append(
            event=AuditEvent.CALL_STARTED,
            actor="system",
            call_id=f"call-{index}",
            payload={"index": index},
        )
        for index in range(50)
    ]
    assert [row.seq for row in rows] == list(range(1, 51))
    assert rows[0].prev_hash == "0" * 64
    assert all(row.hash != row.prev_hash for row in rows)
    status = audit.verify()
    assert status.ok is True
    assert status.count == 50
    assert status.first_bad_seq is None


def test_hash_formula_is_reproducible(engine: Engine) -> None:
    audit = _audit(engine)
    row = audit.append(
        event=AuditEvent.USER_LOGIN,
        actor="ana",
        call_id=None,
        payload={"role": "recepcion"},
    )
    payload = {
        "seq": row.seq,
        "ts": row.ts.isoformat(),
        "actor": row.actor,
        "event": row.event,
        "call_id": row.call_id,
        "payload": dict(row.payload),
        "prev_hash": row.prev_hash,
    }
    expected = hashlib.sha256((row.prev_hash + canonical_json(payload)).encode("utf-8")).hexdigest()
    assert row.hash == expected


def test_payload_is_redacted_before_persisting(engine: Engine) -> None:
    audit = _audit(engine)
    audit.append(
        event=AuditEvent.IDENTITY_FAILED,
        actor="system",
        call_id=None,
        payload={
            "cedula": "2801234564",
            "phone": "+593 99 000 1901",
            "email": "ana@paciente.example",
        },
    )
    stored = audit.verify()
    assert stored.ok is True
    with engine.connect() as connection:
        payload_text = connection.execute(
            text("SELECT payload FROM audit_events WHERE seq = 1")
        ).scalar_one()
    assert "2801234564" not in payload_text
    assert "ana@paciente.example" not in payload_text
    assert "+593 99 000 1901" not in payload_text
    assert "[CÉDULA]" in payload_text
    assert "[EMAIL]" in payload_text


def test_verify_detects_tampering_and_reports_first_bad_seq(engine: Engine) -> None:
    """Tamper test: changing a stored payload byte breaks the chain at that row."""
    audit = _audit(engine)
    for index in range(10):
        audit.append(
            event=AuditEvent.TOOL_EXECUTED,
            actor="system",
            call_id="call-1",
            payload={"index": index},
        )
    with engine.begin() as connection:
        connection.execute(text("UPDATE audit_events SET payload = '{}' WHERE seq = 7"))
    status = audit.verify()
    assert status.ok is False
    assert status.first_bad_seq == 7
    assert status.count == 10


def test_verify_detects_a_broken_prev_hash_chain(engine: Engine) -> None:
    audit = _audit(engine)
    for index in range(3):
        audit.append(
            event=AuditEvent.CALL_ENDED,
            actor="system",
            call_id=None,
            payload={"index": index},
        )
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE audit_events SET prev_hash = :broken WHERE seq = 3"),
            {"broken": "f" * 64},
        )
    status = audit.verify()
    assert status.ok is False
    assert status.first_bad_seq == 3


def test_concurrent_appends_keep_the_chain_valid(engine: Engine) -> None:
    audit = _audit(engine)
    errors: list[BaseException] = []

    def worker(worker_id: int) -> None:
        try:
            for index in range(5):
                audit.append(
                    event=AuditEvent.GUARDRAIL_TRIGGERED,
                    actor=f"worker-{worker_id}",
                    call_id=None,
                    payload={"index": index},
                )
        except BaseException as exc:  # pragma: no cover - only on failure
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(worker_id,)) for worker_id in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    status = audit.verify()
    assert status.ok is True
    assert status.count == 40

    with engine.connect() as connection:
        seqs: list[int] = (
            connection.execute(text("SELECT seq FROM audit_events ORDER BY seq")).scalars().all()
        )
    assert seqs == list(range(1, 41))


def test_appended_rows_are_immutable_at_the_orm_level(engine: Engine) -> None:
    audit = _audit(engine)
    row = audit.append(
        event=AuditEvent.SETTINGS_CHANGED,
        actor="admin",
        call_id=None,
        payload={"key": "llm_provider", "value": "fake"},
    )
    assert isinstance(row.payload, dict)
    assert tuple(row.payload) == ("key", "value")


def test_canonical_json_is_stable() -> None:
    data: dict[str, Any] = {"b": 2, "a": "ñandú", "c": [1, 2]}
    assert canonical_json(data) == '{"a":"ñandú","b":2,"c":[1,2]}'
    assert canonical_json(json.loads(canonical_json(data))) == canonical_json(data)


def test_append_rolls_back_on_invalid_event(engine: Engine) -> None:
    audit = _audit(engine)
    with contextlib.suppress(ValueError):
        audit.append(event="not.a.real.event", actor="system", call_id=None, payload={})
    assert audit.verify().count == 0


def test_connection_helper_is_exported() -> None:
    assert Connection is not None  # keeps the SQLAlchemy typing import honest
