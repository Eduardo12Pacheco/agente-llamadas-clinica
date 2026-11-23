"""Engine creation, PRAGMAs and transaction helpers (D23)."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from clinic_voice_agent.adapters.persistence.db import (
    make_engine,
    session_scope,
    try_load_vec,
    upgrade_to_head,
)
from tests.support.persistence import prepared_engine


def test_make_engine_creates_file_and_pragmas(tmp_path: Path) -> None:
    home = tmp_path / "home"
    engine = make_engine(home)
    try:
        assert (home / "clinic.db").exists()
        with engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            assert connection.exec_driver_sql("PRAGMA busy_timeout").scalar() == 5000
            assert connection.exec_driver_sql("PRAGMA synchronous").scalar() == 1
    finally:
        engine.dispose()


def test_try_load_vec_never_raises(tmp_path: Path) -> None:
    engine = make_engine(tmp_path / "home")
    try:
        with engine.raw_connection() as raw:
            assert isinstance(try_load_vec(raw), bool)
    finally:
        engine.dispose()


def test_session_scope_commits_and_rolls_back(engine: Engine) -> None:
    with session_scope(engine) as session:
        session.execute(
            text(
                "INSERT INTO patients "
                "(id, full_name, cedula, birth_date, sex, phone, email, preferred_branch) "
                "VALUES ('P9001', 'Ana Demo', '2801234564', '1990-01-02', 'F', "
                "'+593 99 000 1901', 'ana@paciente.example', 'URD')"
            )
        )
    with engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM patients")).scalar() == 1

    def _insert_then_fail(session: Session) -> None:
        session.execute(
            text(
                "INSERT INTO patients "
                "(id, full_name, cedula, birth_date, sex, phone, email, preferred_branch) "
                "VALUES ('P9002', 'Luis Demo', '2801234565', '1991-01-02', 'M', "
                "'+593 99 000 1902', 'luis@paciente.example', 'URD')"
            )
        )
        raise RuntimeError("force rollback")

    with pytest.raises(RuntimeError), session_scope(engine) as session:
        _insert_then_fail(session)
    with engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM patients")).scalar() == 1


def test_foreign_keys_are_enforced(engine: Engine) -> None:
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO appointments "
                "(id, patient_id, service_code, practitioner_id, branch, start_at, end_at, "
                "status, created_at, updated_at) "
                "VALUES ('A9001', 'P9999', 'LIM', 'D01', 'URD', "
                "'2026-12-02T08:00:00-05:00', '2026-12-02T08:45:00-05:00', 'scheduled', "
                "'2026-12-01T09:00:00-05:00', '2026-12-01T09:00:00-05:00')"
            )
        )


def test_upgrade_is_idempotent(tmp_path: Path) -> None:
    home, _ = prepared_engine(tmp_path)
    upgrade_to_head(home)
    upgrade_to_head(home)
