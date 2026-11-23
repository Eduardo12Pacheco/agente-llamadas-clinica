"""Build a Twilio Media Streams JSON-lines fixture from a WAV file (T16, D15).

The fixture follows the public Twilio schema (``connected``, ``start``,
``media``, optional ``dtmf`` / ``mark``, ``stop``); it is constructed, not
captured from a live account. Audio is resampled to 8 kHz and μ-law encoded.
"""

from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path

import numpy as np

from clinic_voice_agent.adapters.telephony.wav_file import read_wav_mono_16k
from clinic_voice_agent.domain.audio.mulaw import mulaw_encode
from clinic_voice_agent.domain.audio.resample import resample_pcm16

STREAM_SID = "MZ1234567890abcdef"
CALL_SID = "CA1234567890abcdef"
CHUNK_SAMPLES = 160  # 20 ms at 8 kHz


def build_fixture(path: Path, *, dtmf: str | None = None, mark: bool = False) -> list[dict]:
    pcm16k = read_wav_mono_16k(path)
    pcm8k = resample_pcm16(pcm16k, 16000, 8000)
    samples = np.frombuffer(pcm8k, dtype=np.int16)
    payloads = []
    for start in range(0, samples.size, CHUNK_SAMPLES):
        chunk = samples[start : start + CHUNK_SAMPLES]
        if chunk.size < CHUNK_SAMPLES:
            chunk = np.pad(chunk, (0, CHUNK_SAMPLES - chunk.size))
        payloads.append(mulaw_encode(chunk))
    events: list[dict] = [
        {"event": "connected", "protocol": "Call", "version": "1.0.0"},
        {
            "event": "start",
            "sequenceNumber": "1",
            "streamSid": STREAM_SID,
            "start": {
                "accountSid": "AC00000000000000000000000000000000",
                "streamSid": STREAM_SID,
                "callSid": CALL_SID,
                "tracks": ["inbound"],
                "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1},
                "customParameters": {"direction": "inbound"},
            },
        },
    ]
    sequence = 2
    for index, payload in enumerate(payloads):
        events.append(
            {
                "event": "media",
                "sequenceNumber": str(sequence),
                "streamSid": STREAM_SID,
                "media": {
                    "track": "inbound",
                    "chunk": str(index + 1),
                    "timestamp": str(index * 20),
                    "payload": base64.b64encode(payload).decode("ascii"),
                },
            }
        )
        sequence += 1
    if dtmf:
        events.append(
            {
                "event": "dtmf",
                "sequenceNumber": str(sequence),
                "streamSid": STREAM_SID,
                "dtmf": {"track": "inbound_track", "digit": dtmf[0]},
            }
        )
        sequence += 1
    if mark:
        events.append(
            {
                "event": "mark",
                "sequenceNumber": str(sequence),
                "streamSid": STREAM_SID,
                "mark": {"name": "sentence-0"},
            }
        )
    events.append(
        {
            "event": "stop",
            "sequenceNumber": str(sequence + 1),
            "streamSid": STREAM_SID,
            "stop": {"accountSid": "AC00000000000000000000000000000000", "callSid": CALL_SID},
        }
    )
    return events


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wav", type=Path, help="caller WAV (any rate, mono/stereo)")
    parser.add_argument("out", type=Path, help="output .jsonl fixture")
    parser.add_argument("--dtmf", help="append one DTMF digit event")
    parser.add_argument("--mark", action="store_true", help="append one mark event")
    args = parser.parse_args()
    events = build_fixture(args.wav, dtmf=args.dtmf, mark=args.mark)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        "\n".join(json.dumps(event, separators=(",", ":")) for event in events) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {len(events)} events to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
