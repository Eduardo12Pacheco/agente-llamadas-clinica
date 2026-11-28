"""``docs/openapi.json`` must match the app (T14 acceptance)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from clinic_voice_agent.adapters.api.app import create_app, dump_openapi
from clinic_voice_agent.adapters.persistence.db import engine_scope
from clinic_voice_agent.config import Settings

ROOT = Path(__file__).resolve().parents[3]


def test_openapi_document_is_current() -> None:
    with (
        tempfile.TemporaryDirectory(prefix="clinic-openapi-test-") as raw_home,
        engine_scope(Path(raw_home)) as engine,
    ):
        settings = Settings(
            home=Path(raw_home),
            demo=True,
            llm_provider="fake",
            embed_provider="fake",
            stt_provider="fake",
            tts_engine="fake",
        )
        document = dump_openapi(create_app(settings, engine=engine))
    assert (ROOT / "docs" / "openapi.json").read_text(encoding="utf-8") == document
