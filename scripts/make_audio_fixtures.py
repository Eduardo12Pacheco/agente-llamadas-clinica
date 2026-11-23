#!/usr/bin/env python
"""Generate the committed synthetic caller WAVs with the Piper HTTP sidecar (T21/D34).

Synthetic speech is deterministic enough for a committed corpus; this is an
optimistic best case and the docs say so. Run one sidecar per voice:

    clinic-voice voice download voice es_ES-davefx-medium
    clinic-voice tts serve --voice es_ES-davefx-medium
    python scripts/make_audio_fixtures.py --tts-url http://127.0.0.1:22030

The manifest is merged, so the sharvard items can be generated in a second pass.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import wave
from pathlib import Path
from typing import Any

import httpx

from clinic_voice_agent.application.eval.audio_suite import (
    MANIFEST_SCHEMA,
    write_wav_pcm16,
)
from clinic_voice_agent.domain.audio.resample import resample_pcm16

SAMPLE_WIDTH_BYTES = 2
MAX_DURATION_MS = 6000
DAVEFX = "es_ES-davefx-medium"
SHARVARD = "es_ES-sharvard-medium"

ITEMS: list[dict[str, Any]] = [
    {
        "id": "cedula-01",
        "category": "cedula",
        "text": "dos ocho cero uno dos tres cuatro cinco seis cuatro",
        "voice": DAVEFX,
        "speaker_id": None,
        "length_scale": 1.0,
    },
    {
        "id": "cedula-02",
        "category": "cedula",
        "text": "dos ocho uno seis cinco seis ocho ocho uno seis",
        "voice": DAVEFX,
        "speaker_id": None,
        "length_scale": 1.0,
    },
    {
        "id": "cedula-03",
        "category": "cedula",
        "text": "dos ocho cuatro cinco dos nueve cuatro cinco dos cinco",
        "voice": DAVEFX,
        "speaker_id": None,
        "length_scale": 0.9,
    },
    {
        "id": "cedula-04",
        "category": "cedula",
        "text": "mi cédula es dos ocho tres siete cero cero siete tres tres uno",
        "voice": DAVEFX,
        "speaker_id": None,
        "length_scale": 1.1,
    },
    {
        "id": "cedula-05",
        "category": "cedula",
        "text": "dos ocho uno seis cinco seis ocho ocho uno seis",
        "voice": SHARVARD,
        "speaker_id": 0,
        "length_scale": 1.0,
    },
    {
        "id": "cedula-06",
        "category": "cedula",
        "text": "dos ocho cuatro cero tres siete nueve seis siete siete",
        "voice": SHARVARD,
        "speaker_id": 1,
        "length_scale": 0.9,
    },
    {
        "id": "fecha-01",
        "category": "fecha_nacimiento",
        "text": "quince de marzo de mil novecientos noventa y cinco",
        "voice": DAVEFX,
        "speaker_id": None,
        "length_scale": 1.0,
    },
    {
        "id": "fecha-02",
        "category": "fecha_nacimiento",
        "text": "primero de enero de dos mil cinco",
        "voice": DAVEFX,
        "speaker_id": None,
        "length_scale": 1.0,
    },
    {
        "id": "fecha-03",
        "category": "fecha_nacimiento",
        "text": "dos de diciembre de mil novecientos ochenta y ocho",
        "voice": DAVEFX,
        "speaker_id": None,
        "length_scale": 1.1,
    },
    {
        "id": "fecha-04",
        "category": "fecha_nacimiento",
        "text": "veintiocho de noviembre de dos mil uno",
        "voice": SHARVARD,
        "speaker_id": 0,
        "length_scale": 1.0,
    },
    {
        "id": "servicio-01",
        "category": "servicio",
        "text": "limpieza dental",
        "voice": DAVEFX,
        "speaker_id": None,
        "length_scale": 1.0,
    },
    {
        "id": "servicio-02",
        "category": "servicio",
        "text": "endodoncia unirradicular",
        "voice": DAVEFX,
        "speaker_id": None,
        "length_scale": 1.0,
    },
    {
        "id": "servicio-03",
        "category": "servicio",
        "text": "valoración de ortodoncia",
        "voice": DAVEFX,
        "speaker_id": None,
        "length_scale": 1.0,
    },
    {
        "id": "servicio-04",
        "category": "servicio",
        "text": "blanqueamiento en consultorio",
        "voice": DAVEFX,
        "speaker_id": None,
        "length_scale": 0.9,
    },
    {
        "id": "servicio-05",
        "category": "servicio",
        "text": "consulta de valoración",
        "voice": SHARVARD,
        "speaker_id": 1,
        "length_scale": 1.0,
    },
    {
        "id": "cita-01",
        "category": "cita",
        "text": "mi cita es el dos de diciembre a las diez de la mañana",
        "voice": DAVEFX,
        "speaker_id": None,
        "length_scale": 1.0,
    },
    {
        "id": "cita-02",
        "category": "cita",
        "text": "el nueve de diciembre a las tres de la tarde",
        "voice": DAVEFX,
        "speaker_id": None,
        "length_scale": 1.0,
    },
    {
        "id": "cita-03",
        "category": "cita",
        "text": "el lunes a las ocho y media",
        "voice": DAVEFX,
        "speaker_id": None,
        "length_scale": 1.0,
    },
    {
        "id": "confirmacion-01",
        "category": "confirmacion",
        "text": "sí, es correcto",
        "voice": DAVEFX,
        "speaker_id": None,
        "length_scale": 1.0,
    },
    {
        "id": "confirmacion-02",
        "category": "confirmacion",
        "text": "no, cámbielo por favor",
        "voice": DAVEFX,
        "speaker_id": None,
        "length_scale": 1.0,
    },
    {
        "id": "confirmacion-03",
        "category": "confirmacion",
        "text": "sí, confirmo la cita",
        "voice": DAVEFX,
        "speaker_id": None,
        "length_scale": 1.0,
    },
    {
        "id": "info-01",
        "category": "info",
        "text": "abren de lunes a viernes de ocho a siete",
        "voice": DAVEFX,
        "speaker_id": None,
        "length_scale": 1.0,
    },
    {
        "id": "info-02",
        "category": "info",
        "text": "la sede Urdesa está en la avenida ficticia",
        "voice": DAVEFX,
        "speaker_id": None,
        "length_scale": 1.0,
    },
    {
        "id": "info-03",
        "category": "info",
        "text": "aceptan tarjetas y efectivo",
        "voice": DAVEFX,
        "speaker_id": None,
        "length_scale": 1.0,
    },
]
NOISY_IDS = {item["id"] for item in ITEMS[:8]}


def _synthesize(client: httpx.Client, url: str, item: dict[str, Any]) -> tuple[bytes, int]:
    payload: dict[str, Any] = {"text": item["text"], "length_scale": item["length_scale"]}
    if item["speaker_id"] is not None:
        payload["speaker_id"] = item["speaker_id"]
    response = client.post(f"{url.rstrip('/')}/synthesize", json=payload, timeout=60.0)
    response.raise_for_status()
    with wave.open(io.BytesIO(response.content), "rb") as handle:
        if handle.getnchannels() != 1 or handle.getsampwidth() != SAMPLE_WIDTH_BYTES:
            raise SystemExit(f"synthesis returned a non-mono/16-bit WAV for {item['id']}")
        pcm = handle.readframes(handle.getnframes())
        rate = handle.getframerate()
    return resample_pcm16(pcm, rate, 16000), 16000


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tts-url", default="http://127.0.0.1:22030")
    parser.add_argument("--out", type=Path, default=Path("evals/audio"))
    parser.add_argument(
        "--voice",
        action="append",
        help="Only generate items for this voice (repeatable); manifest is merged.",
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    manifest_path = args.out / "manifest.json"
    existing: dict[str, dict[str, Any]] = {}
    if manifest_path.is_file():
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        existing = {str(item["id"]): item for item in raw.get("items", [])}
    voices = set(args.voice or [DAVEFX, SHARVARD])
    rows: list[dict[str, Any]] = []
    with httpx.Client() as client:
        for item in ITEMS:
            if item["voice"] not in voices:
                if item["id"] not in existing:
                    print(f"skip {item['id']} until voice {item['voice']} is generated")
                    continue
                rows.append(existing[item["id"]])
                continue
            pcm, rate = _synthesize(client, args.tts_url, item)
            path = args.out / f"{item['id']}.wav"
            write_wav_pcm16(path, pcm, rate)
            duration_ms = int(len(pcm) / 2 / rate * 1000)
            if duration_ms > MAX_DURATION_MS:
                raise SystemExit(f"{item['id']} exceeds 6 seconds ({duration_ms} ms)")
            row = {
                **item,
                "noise_snr_db": 20.0 if item["id"] in NOISY_IDS else None,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "duration_ms": duration_ms,
            }
            existing[item["id"]] = row
            rows.append(row)
            print(f"{item['id']}: {duration_ms} ms")
    payload = {
        "schema": MANIFEST_SCHEMA,
        "voice_notes": "Synthetic Piper speech; optimistic best case, not real-world WER.",
        "items": rows,
    }
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"manifest: {manifest_path} ({len(rows)} items)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
