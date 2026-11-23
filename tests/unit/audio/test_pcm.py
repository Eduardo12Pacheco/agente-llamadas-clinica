"""PCM16 conversion, framing and level helpers (S21)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from clinic_voice_agent.domain.audio.pcm import (
    float32_to_pcm16,
    frame_size_bytes,
    pcm16_to_float32,
    rms_dbfs,
    split_frames,
)
from tests.support.audio import silence_pcm16, sine_pcm16


def test_pcm16_to_float32_normalizes_full_scale() -> None:
    samples = pcm16_to_float32(np.array([0, 32767, -32768], dtype=np.int16).tobytes())
    assert samples.dtype == np.float32
    assert samples[0] == pytest.approx(0.0)
    assert samples[1] == pytest.approx(32767 / 32768)
    assert samples[2] == pytest.approx(-1.0)


def test_pcm16_float_round_trip_is_within_one_lsb() -> None:
    original = np.array([0, 1, -1, 1234, -1234, 32767, -32768], dtype=np.int16)
    restored = np.frombuffer(float32_to_pcm16(pcm16_to_float32(original.tobytes())), dtype=np.int16)
    assert np.max(np.abs(restored.astype(np.int32) - original.astype(np.int32))) <= 1


def test_float32_to_pcm16_clips_out_of_range_values() -> None:
    pcm = float32_to_pcm16(np.array([2.0, -2.0, 0.0], dtype=np.float32))
    assert np.frombuffer(pcm, dtype=np.int16).tolist() == [32767, -32768, 0]


def test_float32_to_pcm16_is_total_for_nan_and_empty() -> None:
    assert float32_to_pcm16(np.array([], dtype=np.float32)) == b""
    samples = np.frombuffer(
        float32_to_pcm16(np.array([np.nan, np.inf, -np.inf], dtype=np.float32)), dtype=np.int16
    )
    assert samples[0] == 0
    assert samples[1] == 32767
    assert samples[2] == -32768


def test_rms_dbfs_of_silence_full_scale_and_half_scale() -> None:
    assert rms_dbfs(silence_pcm16(16000, 0.1)) <= -100.0
    full = np.full(1600, 32767, dtype=np.int16).tobytes()
    assert rms_dbfs(full) == pytest.approx(20 * math.log10(32767 / 32768), abs=0.05)
    half = np.full(1600, 16384, dtype=np.int16).tobytes()
    assert rms_dbfs(half) == pytest.approx(-6.02, abs=0.1)


def test_rms_dbfs_accepts_arrays_and_empty_pcm() -> None:
    assert rms_dbfs(np.array([], dtype=np.int16)) <= -100.0
    assert rms_dbfs(np.array([32767, -32768], dtype=np.int16)) == pytest.approx(0.0, abs=0.01)


@pytest.mark.parametrize(
    ("rate", "ms", "expected"),
    [(16000, 20, 640), (8000, 20, 320), (22050, 20, 882), (16000, 10, 320)],
)
def test_frame_size_bytes(rate: int, ms: int, expected: int) -> None:
    assert frame_size_bytes(rate, ms) == expected


def test_split_frames_pads_the_last_frame() -> None:
    pcm = sine_pcm16(440, 16000, 0.0625)  # 1000 samples = 2000 bytes
    frames = split_frames(pcm, 640)
    assert len(frames) == 4
    assert all(len(frame) == 640 for frame in frames)
    assert frames[-1][-80:] == bytes(80)
    assert b"".join(frames[:2]) == pcm[:1280]


def test_split_frames_without_padding_drops_the_tail() -> None:
    pcm = bytes(range(256)) * 4  # 1024 bytes
    frames = split_frames(pcm, 320, pad=False)
    assert len(frames) == 3
    assert b"".join(frames) == pcm[:960]


def test_split_frames_of_empty_input_is_empty() -> None:
    assert split_frames(b"", 640) == []


def test_frame_and_split_helpers_reject_invalid_sizes() -> None:
    with pytest.raises(ValueError, match="sample_rate"):
        frame_size_bytes(0)
    with pytest.raises(ValueError, match="ms"):
        frame_size_bytes(16000, 0)
    with pytest.raises(ValueError, match="positive even"):
        split_frames(b"", 0)


def test_split_frames_of_an_exact_multiple_has_no_padding() -> None:
    frames = split_frames(b"abcd", 2, pad=True)
    assert frames == [b"ab", b"cd"]
