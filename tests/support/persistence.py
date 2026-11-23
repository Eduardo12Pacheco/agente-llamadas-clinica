"""Helpers to build an isolated, migrated persistence stack in tests."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine

from clinic_voice_agent.adapters.persistence.db import make_engine, upgrade_to_head


def prepared_engine(tmp_path: Path) -> tuple[Path, Engine]:
    """Create a temporary data directory, run migrations and return its engine."""
    home = tmp_path / "clinic-home"
    home.mkdir(parents=True, exist_ok=True)
    engine = make_engine(home)
    upgrade_to_head(home)
    return home, engine
