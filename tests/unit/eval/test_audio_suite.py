"""Audio suite logic without real models (T21/D34)."""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from clinic_voice_agent.adapters.audio.fake_tts import FakeTts
from clinic_voice_agent.adapters.audio.scripted_stt import ScriptedStt
from clinic_voice_agent.application.eval.audio_suite import (
    MANIFEST_SCHEMA,
    add_white_noise,
    load_manifest,
    make_thresholds,
    measure_items,
    summarize,
    write_wav_pcm16,
)


def _silence(seconds: float = 0.2) -> bytes:
    samples = np.zeros(int(16000 * seconds), dtype=np.int16)
    return samples.tobytes()


def _manifest(tmp_path: Path) -> Path:
    items = []
    categories = ["cedula", "fecha_nacimiento", "servicio", "cita", "confirmacion", "info"]
    for index in range(24):
        pcm = _silence(0.1)
        path = tmp_path / f"item-{index}.wav"
        write_wav_pcm16(path, pcm)
        items.append(
            {
                "id": f"item-{index}",
                "category": categories[index % len(categories)],
                "text": "dos ocho cero uno dos tres cuatro cinco seis cuatro",
                "voice": "es_ES-davefx-medium",
                "speaker_id": None,
                "length_scale": 1.0,
                "noise_snr_db": 20.0 if index < 8 else None,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "duration_ms": 100,
            }
        )
    payload = {"schema": MANIFEST_SCHEMA, "items": items}
    (tmp_path / "manifest.json").write_text(json.dumps(payload), encoding="utf-8")
    return tmp_path


def test_manifest_validates_hashes_size_and_count(tmp_path: Path) -> None:
    directory = _manifest(tmp_path)
    items = load_manifest(directory)
    assert len(items) == 24
    assert items[0].category == "cedula"
    (directory / "item-0.wav").write_bytes(b"not a wav")
    with pytest.raises(Exception, match="SHA-256"):
        load_manifest(directory)


def test_measure_and_summarize_with_fakes(tmp_path: Path) -> None:
    directory = _manifest(tmp_path)
    items = load_manifest(directory)
    stt = ScriptedStt(["dos ocho cero uno dos tres cuatro cinco seis cuatro"] * 24, strict=False)
    measurements = asyncio.run(measure_items(items, stt))
    result = summarize(measurements, first_audio_ms=[100, 200, 300, 400, 500])
    assert set(result["summary"]) >= {
        "wer",
        "wer_noisy",
        "cedula_exact",
        "first_audio_p95_ms",
        "ceiling_met",
    }
    assert result["summary"]["wer"] == 0.0
    assert result["summary"]["cedula_exact"] == 1.0
    assert result["summary"]["ceiling_met"] is True
    assert {row["category"] for row in result["categories"]} == {
        "cedula",
        "fecha_nacimiento",
        "servicio",
        "cita",
        "confirmacion",
        "info",
    }


def test_noise_and_thresholds_are_deterministic(tmp_path: Path) -> None:
    pcm = (np.ones(1600, dtype=np.int16) * 1000).tobytes()
    assert add_white_noise(pcm, 20.0) == add_white_noise(pcm, 20.0)
    thresholds = make_thresholds(
        model="base",
        overall_wer=0.2,
        categories=[{"category": "cedula", "wer": 0.1}],
        ceiling_met=True,
    )
    assert thresholds["overall_wer"] == 0.25
    assert thresholds["categories"][0]["wer"] == 0.13
    assert thresholds["ceiling_met"] is True


def test_fake_tts_still_synthesizes_for_pipeline_tests() -> None:
    audio = asyncio.run(FakeTts().synthesize("Hola, buenos días."))
    assert audio.sample_rate == 16000
    assert len(audio.pcm16) > 0
