"""Shared fixtures for the application service tests (T7)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from clinic_voice_agent.adapters.persistence.seed import seed_demo
from clinic_voice_agent.bootstrap import build_services
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock
from tests.support.persistence import prepared_engine


@pytest.fixture
def clinic(tmp_path):
    """A migrated SQLite database seeded with the deterministic demo data."""
    home, engine = prepared_engine(tmp_path)
    clock = FakeClock(DEMO_NOW)
    settings = Settings(
        home=home,
        embed_provider="fake",
        synthetic_data=True,
        identity_salt="test-salt",
    )
    seed_demo(engine, clock)
    bundle = build_services(engine, clock, settings)
    bundle.calls.start(call_id="CALL-T7", channel="text")
    return SimpleNamespace(
        home=home,
        engine=engine,
        clock=clock,
        settings=settings,
        bundle=bundle,
    )
