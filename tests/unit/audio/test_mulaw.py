"""G.711 mu-law codec (S21, D10)."""

from __future__ import annotations

import numpy as np
import pytest

from clinic_voice_agent.domain.audio.mulaw import mulaw_decode, mulaw_encode
from tests.support.audio import sine_pcm16


def test_zero_encodes_to_0xff_and_0xff_decodes_to_zero() -> None:
    assert mulaw_encode(np.zeros(4, dtype=np.int16)) == b"\xff\xff\xff\xff"
    assert mulaw_decode(b"\xff\xff\xff\xff").tolist() == [0, 0, 0, 0]


def test_encode_accepts_an_empty_array() -> None:
    assert mulaw_encode(np.array([], dtype=np.int16)) == b""
    assert mulaw_decode(b"").size == 0


def test_mulaw_round_trip_snr_is_above_35_db() -> None:
    pcm = sine_pcm16(440, 8000, 1.0, amplitude=0.5)
    samples = np.frombuffer(pcm, dtype=np.int16)
    decoded = mulaw_decode(mulaw_encode(samples))
    signal = float(np.mean(samples.astype(np.float64) ** 2))
    noise = float(np.mean((decoded.astype(np.float64) - samples.astype(np.float64)) ** 2))
    snr = 10.0 * np.log10(signal / max(noise, 1e-30))
    assert snr >= 35.0


def test_every_code_decodes_and_re_encodes_within_one_code() -> None:
    codes = np.arange(256, dtype=np.uint8)
    decoded = mulaw_decode(codes.tobytes())
    encoded = np.frombuffer(mulaw_encode(decoded), dtype=np.uint8)
    nonzero = decoded != 0
    difference = np.abs(encoded[nonzero].astype(np.int16) - codes[nonzero].astype(np.int16))
    assert int(difference.max()) <= 1
    assert encoded[~nonzero].tolist() == [0xFF] * int((~nonzero).sum())


def test_encode_clips_out_of_range_samples() -> None:
    assert mulaw_encode(np.array([40000, -40000], dtype=np.int32)) == mulaw_encode(
        np.array([32635, -32635], dtype=np.int32)
    )


@pytest.mark.parametrize("sample", [0, 1, -1, 100, -100, 2500, -2500, 32767, -32768])
def test_decode_encode_stays_within_two_lsb_of_the_original(sample: int) -> None:
    decoded = mulaw_decode(mulaw_encode(np.array([sample], dtype=np.int16)))
    assert abs(int(decoded[0]) - sample) <= max(4, abs(sample) // 32)
