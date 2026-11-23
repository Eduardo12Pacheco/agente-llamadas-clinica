"""Migrations apply cleanly and match the ORM metadata (T5 acceptance)."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text

from clinic_voice_agent.adapters.persistence.db import make_engine, upgrade_to_head
from clinic_voice_agent.adapters.persistence.models import Base

pytestmark = pytest.mark.integration

EXPECTED_TABLES = {
    "users",
    "sessions",
    "patients",
    "clinical_records",
    "practitioners",
    "services",
    "appointments",
    "appointment_changes",
    "calls",
    "call_turns",
    "tickets",
    "approvals",
    "identity_attempts",
    "audit_events",
    "traces",
    "eval_runs",
    "app_settings",
    "kb_documents",
    "alembic_version",
}


def test_upgrade_creates_the_expected_schema(tmp_path: Path) -> None:
    home = tmp_path / "home"
    upgrade_to_head(home)

    engine = make_engine(home)
    try:
        tables = set(inspect(engine).get_table_names())
        assert tables >= EXPECTED_TABLES
        with engine.connect() as connection:
            revision = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()
        assert revision
    finally:
        engine.dispose()


def test_model_and_migration_metadata_do_not_drift(tmp_path: Path) -> None:
    home = tmp_path / "home"
    upgrade_to_head(home)
    engine = make_engine(home)
    try:
        with engine.connect() as connection:
            context = MigrationContext.configure(
                connection, opts={"compare_type": False, "compare_server_default": False}
            )
            diff = compare_metadata(context, Base.metadata)
        assert diff == []
    finally:
        engine.dispose()


def test_upgrade_twice_is_a_no_op(tmp_path: Path) -> None:
    home = tmp_path / "home"
    upgrade_to_head(home)
    upgrade_to_head(home)
    engine = make_engine(home)
    try:
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM patients")).scalar() == 0
    finally:
        engine.dispose()


def test_indexes_exist(tmp_path: Path) -> None:
    home = tmp_path / "home"
    upgrade_to_head(home)
    engine = make_engine(home)
    try:
        inspector = inspect(engine)
        tracked = ("appointments", "calls", "call_turns", "audit_events", "identity_attempts")
        indexes = {
            table: {tuple(index["column_names"]) for index in inspector.get_indexes(table)}
            for table in tracked
        }
        assert ("patient_id", "start_at") in indexes["appointments"]
        assert ("started_at",) in indexes["calls"]
        assert ("call_id", "idx") in indexes["call_turns"]
        assert ("call_id",) in indexes["audit_events"]
        assert ("cedula_hash", "at") in indexes["identity_attempts"]
    finally:
        engine.dispose()
