"""Real audio round-trip run (T21/S47); Linux with models and the Piper sidecar."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

from clinic_voice_agent import bootstrap
from clinic_voice_agent.application.eval.audio_suite import (
    load_manifest,
    measure_items,
    summarize,
)
from clinic_voice_agent.config import Settings

pytestmark = [
    pytest.mark.audio,
    pytest.mark.skipif(sys.platform != "linux", reason="audio suite runs on Linux CI"),
]


@pytest.mark.skipif(
    os.environ.get("CLINIC_RUN_AUDIO_TESTS") != "1",
    reason="set CLINIC_RUN_AUDIO_TESTS=1 to run the real speech models",
)
@pytest.mark.network
@pytest.mark.asyncio
async def test_audio_suite_measures_wer_and_cedula_exact_match() -> None:
    items = load_manifest(Path.cwd() / "evals" / "audio")
    settings = Settings(
        home=Path(tempfile.mkdtemp(prefix="clinic-audio-test-")),
        demo=True,
        stt_provider="faster-whisper",
        stt_model=os.environ.get("CLINIC_STT_MODEL", "small"),
        tts_engine="piper-http",
        llm_provider="fake",
        embed_provider="fake",
    )
    stt = bootstrap.build_stt(settings)
    measurements = await measure_items(items, stt)
    summary = summarize(measurements, first_audio_ms=[100, 200, 300, 400, 500])
    assert len(measurements) == len(items)
    assert 0.0 <= summary["summary"]["wer"] <= 1.0
    assert summary["summary"]["wer"] <= 0.40
    assert 0.0 <= summary["summary"]["cedula_exact"] <= 1.0
    assert isinstance(summary["summary"]["ceiling_met"], bool)
