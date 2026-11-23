"""Audio round-trip suite: WER, cédula exact-match and pipeline latency (T21/D34).

The real-model run carries the ``audio`` marker; the logic in this module is
exercised without models using ``ScriptedStt``/``FakeTts`` so the Python
coverage gate never depends on a model download.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import wave
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from clinic_voice_agent.application.ports import SttPort
from clinic_voice_agent.domain.speech.asr_normalize import normalize_for_wer
from clinic_voice_agent.domain.speech.digits import extract_cedula
from clinic_voice_agent.domain.speech.wer import word_error_rate

HARD_CEILING_WER = 0.40
HARD_CEILING_CEDULA_EXACT = 0.75
NOISY_ITEMS = 8
NOISE_SEED = 20261122
MANIFEST_SCHEMA = "clinic-voice.audio-manifest/v1"
MIN_ITEMS = 24
MAX_ITEM_MS = 6000
SAMPLE_RATE = 16000
SAMPLE_WIDTH_BYTES = 2
THRESHOLDS_SCHEMA = "clinic-voice.audio-thresholds/v1"
PipelineTurn = Callable[[bytes], Awaitable[Mapping[str, int]]]


class AudioManifestError(ValueError):
    """The audio manifest or one WAV file is missing or inconsistent."""


@dataclass(frozen=True, slots=True)
class AudioItem:
    """One committed synthetic caller recording."""

    id: str
    category: str
    text: str
    voice: str
    speaker_id: int | None
    length_scale: float
    noise_snr_db: float | None
    sha256: str
    duration_ms: int
    path: Path


@dataclass(frozen=True, slots=True)
class AudioMeasurement:
    """Result of the media pass for one item."""

    item: AudioItem
    hypothesis: str
    wer: float
    cedula_exact: bool | None


def load_manifest(directory: Path, *, verify_hashes: bool = True) -> list[AudioItem]:
    """Load and validate ``evals/audio/manifest.json``."""
    manifest_path = directory / "manifest.json"
    if not manifest_path.is_file():
        raise AudioManifestError(f"missing manifest: {manifest_path}")
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema") != MANIFEST_SCHEMA:
        raise AudioManifestError("manifest schema is not clinic-voice.audio-manifest/v1")
    rows = payload.get("items")
    if not isinstance(rows, list) or len(rows) < MIN_ITEMS:
        raise AudioManifestError("manifest needs at least 24 items")
    items: list[AudioItem] = []
    total_bytes = 0
    for row in rows:
        if not isinstance(row, dict):
            raise AudioManifestError("manifest item is not an object")
        try:
            item = AudioItem(
                id=str(row["id"]),
                category=str(row["category"]),
                text=str(row["text"]),
                voice=str(row["voice"]),
                speaker_id=int(row["speaker_id"]) if row.get("speaker_id") is not None else None,
                length_scale=float(row.get("length_scale", 1.0)),
                noise_snr_db=float(row["noise_snr_db"])
                if row.get("noise_snr_db") is not None
                else None,
                sha256=str(row["sha256"]),
                duration_ms=int(row["duration_ms"]),
                path=directory / f"{row['id']}.wav",
            )
        except (KeyError, TypeError, ValueError) as error:
            raise AudioManifestError(f"invalid manifest item: {error}") from error
        if not item.path.is_file():
            raise AudioManifestError(f"missing WAV: {item.path}")
        data = item.path.read_bytes()
        total_bytes += len(data)
        if verify_hashes and hashlib.sha256(data).hexdigest() != item.sha256:
            raise AudioManifestError(f"SHA-256 mismatch for {item.path.name}")
        if item.duration_ms > MAX_ITEM_MS:
            raise AudioManifestError(f"{item.path.name} exceeds 6 s")
        items.append(item)
    if total_bytes > 4 * 1024 * 1024:
        raise AudioManifestError(f"audio corpus exceeds 4 MB ({total_bytes} bytes)")
    return items


def read_wav_pcm16_16k(path: Path) -> bytes:
    """Read a mono 16 kHz PCM16 WAV, rejecting any other format."""
    with wave.open(str(path), "rb") as handle:
        if handle.getnchannels() != 1 or handle.getsampwidth() != SAMPLE_WIDTH_BYTES:
            raise AudioManifestError(f"{path.name} must be mono 16-bit PCM")
        if handle.getframerate() != SAMPLE_RATE:
            raise AudioManifestError(f"{path.name} must be 16 kHz")
        return handle.readframes(handle.getnframes())


def add_white_noise(pcm: bytes, snr_db: float, *, seed: int = NOISE_SEED) -> bytes:
    """Add deterministic white noise at the requested SNR (for the noisy pass)."""
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    if samples.size == 0:
        return pcm
    signal_power = float(np.mean(samples**2)) or 1.0
    noise_power = signal_power / (10 ** (snr_db / 10.0))
    generator = np.random.default_rng(seed)
    noise = generator.normal(0.0, math.sqrt(noise_power), samples.size)
    return np.clip(samples + noise, -32768, 32767).astype(np.int16).tobytes()


def write_wav_pcm16(path: Path, pcm: bytes, sample_rate: int = 16000) -> None:
    """Write mono PCM16 WAV bytes (used by the fixture generator)."""
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm)


def wav_bytes_to_pcm16(data: bytes) -> tuple[bytes, int]:
    """Extract PCM16 frames and the sample rate from WAV bytes."""
    with wave.open(io.BytesIO(data), "rb") as handle:
        return handle.readframes(handle.getnframes()), handle.getframerate()


def _cedula_exact(reference: str, hypothesis: str) -> bool | None:
    ref_cedula = extract_cedula(reference)
    hyp_cedula = extract_cedula(hypothesis)
    if ref_cedula is None:
        return None
    return ref_cedula == hyp_cedula


async def measure_items(
    items: Sequence[AudioItem],
    stt: SttPort,
    *,
    noisy_items: int = NOISY_ITEMS,
) -> list[AudioMeasurement]:
    """Transcribe every item once, plus the first N items with white noise."""
    measurements: list[AudioMeasurement] = []
    for index, item in enumerate(items):
        pcm = read_wav_pcm16_16k(item.path)
        if index < noisy_items and item.noise_snr_db is not None:
            pcm = add_white_noise(pcm, item.noise_snr_db, seed=NOISE_SEED + index)
        transcript = await stt.transcribe(pcm)
        hypothesis = transcript.text
        measurements.append(
            AudioMeasurement(
                item=item,
                hypothesis=hypothesis,
                wer=word_error_rate(normalize_for_wer(item.text), normalize_for_wer(hypothesis)),
                cedula_exact=_cedula_exact(item.text, hypothesis)
                if item.category == "cedula"
                else None,
            )
        )
    return measurements


def summarize(
    measurements: Sequence[AudioMeasurement],
    *,
    first_audio_ms: Sequence[int] = (),
    thresholds: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the audio ``summary`` (A2.3 keys) and a per-category table."""
    if not measurements:
        raise AudioManifestError("no audio measurements")
    categories = sorted({measurement.item.category for measurement in measurements})
    rows: list[dict[str, Any]] = []
    for category in categories:
        subset = [
            (index, item)
            for index, item in enumerate(measurements)
            if item.item.category == category
        ]
        noisy_subset = [
            item.wer
            for index, item in subset
            if index < NOISY_ITEMS and item.item.noise_snr_db is not None
        ]
        rows.append(
            {
                "category": category,
                "items": len(subset),
                "wer": round(sum(item.wer for _, item in subset) / len(subset), 4),
                "wer_noisy": round(sum(noisy_subset) / len(noisy_subset), 4)
                if noisy_subset
                else None,
                "cedula_exact": _ratio(
                    [item.cedula_exact for _, item in subset if item.cedula_exact is not None]
                ),
                "first_audio_p95_ms": _percentile(first_audio_ms, 0.95) if first_audio_ms else None,
            }
        )
    overall = round(sum(item.wer for item in measurements) / len(measurements), 4)
    cedula_values = [item.cedula_exact for item in measurements if item.cedula_exact is not None]
    cedula_exact = _ratio(cedula_values)
    noisy = [
        item.wer
        for index, item in enumerate(measurements)
        if index < NOISY_ITEMS and item.item.noise_snr_db is not None
    ]
    wer_noisy = round(sum(noisy) / len(noisy), 4) if noisy else None
    first_audio_p95 = _percentile(first_audio_ms, 0.95) if first_audio_ms else 0
    ceiling_met = overall <= HARD_CEILING_WER and cedula_exact >= HARD_CEILING_CEDULA_EXACT
    summary: dict[str, Any] = {
        "wer": overall,
        "wer_noisy": wer_noisy,
        "cedula_exact": cedula_exact,
        "first_audio_p95_ms": first_audio_p95,
        "ceiling_met": ceiling_met,
    }
    if thresholds:
        summary["thresholds_met"] = compare_thresholds(
            overall_wer=overall,
            categories=rows,
            thresholds=thresholds,
        )
    return {"summary": summary, "categories": rows}


def _ratio(values: Sequence[bool]) -> float:
    return round(sum(1 for value in values if value) / len(values), 4) if values else 0.0


def _percentile(values: Sequence[int], fraction: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    rank = max(1, math.ceil(fraction * len(ordered)))
    return int(ordered[min(rank - 1, len(ordered) - 1)])


def compare_thresholds(
    *, overall_wer: float, categories: Sequence[Mapping[str, Any]], thresholds: Mapping[str, Any]
) -> bool:
    """Return whether a run stays within the committed baseline thresholds."""
    baseline = thresholds.get("overall_wer")
    if isinstance(baseline, int | float) and overall_wer > float(baseline):
        return False
    by_category = {
        str(row.get("category")): float(str(row.get("wer")))
        for row in thresholds.get("categories") or ()
        if isinstance(row, Mapping) and row.get("wer") is not None
    }
    for row in categories:
        limit = by_category.get(str(row.get("category")))
        if limit is not None and float(row.get("wer", 0.0)) > limit:
            return False
    return True


def make_thresholds(
    *,
    model: str,
    overall_wer: float,
    categories: Sequence[Mapping[str, Any]],
    ceiling_met: bool,
) -> dict[str, Any]:
    """Build ``thresholds.json`` as ``ceil(measured * 1.25 * 100) / 100``."""

    def headroom(value: float) -> float:
        return math.ceil(value * 1.25 * 100) / 100

    return {
        "schema": THRESHOLDS_SCHEMA,
        "model": model,
        "overall_wer": headroom(overall_wer),
        "categories": [
            {"category": row["category"], "wer": headroom(float(row["wer"]))} for row in categories
        ],
        "cedula_exact_min": HARD_CEILING_CEDULA_EXACT,
        "ceiling_met": ceiling_met,
    }


async def run_pipeline_turns(
    items: Sequence[AudioItem],
    run_turn: PipelineTurn,
    *,
    count: int = 5,
) -> list[dict[str, int]]:
    """Run the first ``count`` committed WAVs through the real STT/LLM/TTS pipeline."""
    results: list[dict[str, int]] = []
    for item in list(items)[:count]:
        pcm = read_wav_pcm16_16k(item.path)
        results.append(dict(await run_turn(pcm)))
    return results


def audio_report_payload(
    *,
    model: str,
    provider: str,
    measurement: Mapping[str, Any],
    pipeline_turns: Sequence[Mapping[str, int]],
) -> dict[str, Any]:
    """Serialize one audio run (``audio-base.json``)."""
    summary = dict(measurement["summary"])
    summary["first_audio_p95_ms"] = _percentile(
        [int(turn.get("first_audio_ms", 0)) for turn in pipeline_turns], 0.95
    )
    return {
        "schema": "clinic-voice.eval-report/v1",
        "model": model,
        "provider": provider,
        "kind": "audio",
        "metrics": summary,
        "categories": list(measurement["categories"]),
        "pipeline": [dict(turn) for turn in pipeline_turns],
        "audio": {
            "model": model,
            "categories": list(measurement["categories"]),
            "pipeline": [dict(turn) for turn in pipeline_turns],
        },
    }


__all__ = [
    "HARD_CEILING_CEDULA_EXACT",
    "HARD_CEILING_WER",
    "MANIFEST_SCHEMA",
    "THRESHOLDS_SCHEMA",
    "AudioItem",
    "AudioManifestError",
    "AudioMeasurement",
    "add_white_noise",
    "audio_report_payload",
    "compare_thresholds",
    "load_manifest",
    "make_thresholds",
    "measure_items",
    "read_wav_pcm16_16k",
    "run_pipeline_turns",
    "summarize",
    "wav_bytes_to_pcm16",
    "write_wav_pcm16",
]
