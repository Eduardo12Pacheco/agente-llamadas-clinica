"""Runtime settings persisted in ``app_settings`` (T5)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Engine

from clinic_voice_agent.adapters.persistence.settings_store import SqliteSettingsStore
from clinic_voice_agent.domain.clock import TZ

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=TZ)


def test_get_set_and_all(engine: Engine) -> None:
    store = SqliteSettingsStore(engine)
    assert store.get("llm_provider") is None
    store.set("llm_provider", "fake", updated_by="admin", updated_at=NOW)
    store.set("recording_enabled", True, updated_by="admin", updated_at=NOW)
    assert store.get("llm_provider") == "fake"
    assert store.get("recording_enabled") is True
    assert store.all() == {"llm_provider": "fake", "recording_enabled": True}


def test_set_is_an_upsert_and_records_the_actor(engine: Engine) -> None:
    store = SqliteSettingsStore(engine)
    store.set("tts_voice", "es_ES-davefx-medium", updated_by="admin", updated_at=NOW)
    store.set("tts_voice", "es_ES-sharvard-medium", updated_by="clinician", updated_at=NOW)
    assert store.get("tts_voice") == "es_ES-sharvard-medium"
    record = store.record("tts_voice")
    assert record is not None
    assert record.updated_by == "clinician"
    assert record.updated_at == NOW


def test_values_are_json_serialisable(engine: Engine) -> None:
    store = SqliteSettingsStore(engine)
    store.set("nested", {"a": [1, 2, 3]}, updated_by="admin", updated_at=NOW)
    assert store.get("nested") == {"a": [1, 2, 3]}
