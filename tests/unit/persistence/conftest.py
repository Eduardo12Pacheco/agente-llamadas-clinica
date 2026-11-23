"""Fixtures for persistence unit tests."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine

from clinic_voice_agent.adapters.persistence.db import session_scope
from clinic_voice_agent.adapters.persistence.models import PractitionerRow, ServiceRow
from tests.support.persistence import prepared_engine


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    _, engine = prepared_engine(tmp_path)
    with session_scope(engine) as session:
        session.add(
            PractitionerRow(
                id="D01",
                name="Valeria Mendoza",
                specialty="Odontología general",
                branches=["URD"],
                days={"URD": [0, 1, 2, 3, 4]},
            )
        )
        session.add(
            ServiceRow(
                code="LIM",
                name="Limpieza dental (profilaxis)",
                duration_min=45,
                price_cents=4000,
                practitioner_ids=["D01", "D05"],
            )
        )
    yield engine
    engine.dispose()
