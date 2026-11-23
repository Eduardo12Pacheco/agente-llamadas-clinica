"""Two-channel WAV recorder aligned to the frame clock (D21, T16)."""

from __future__ import annotations

import os
import wave
from pathlib import Path

import numpy as np
import pytest

from clinic_voice_agent.adapters.audio.wav_recorder import WavRecorder
from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock


def _frame(value: int) -> bytes:
    return np.full(320, value, dtype=np.int16).tobytes()


def _read(path: Path) -> tuple[wave._wave_params, np.ndarray]:
    with wave.open(str(path), "rb") as handle:
        params = handle.getparams()
        raw = handle.readframes(handle.getnframes())
    samples = np.frombuffer(raw, dtype=np.int16).reshape(-1, 2)
    return params, samples


def _read_channels(path: Path) -> tuple[np.ndarray, np.ndarray]:
    params, samples = _read(path)
    assert params.nchannels == 2
    return samples[:, 0], samples[:, 1]


def _frame_values(samples: np.ndarray) -> list[int]:
    """Return the constant value of each 320-sample frame."""
    assert samples.size % 320 == 0
    return [int(value) for value in samples.reshape(-1, 320)[:, 0]]


def test_recorder_writes_two_channels_with_silence_padding(tmp_path: Path) -> None:
    clock = FakeClock(DEMO_NOW)
    recorder = WavRecorder(tmp_path, clock=clock)
    recorder.open("CALL-1")
    for index in range(3):
        recorder.write(caller=_frame(100 + index), agent=None)
        clock.advance(0.02)
    for index in range(2):
        recorder.write(caller=None, agent=_frame(500 + index))
        clock.advance(0.02)
    path = recorder.close()
    assert path is not None
    caller, agent = _read_channels(path)
    assert caller.size == 5 * 320
    assert _frame_values(caller) == [100, 101, 102, 0, 0]
    assert _frame_values(agent) == [0, 0, 0, 500, 501]


def test_recorder_duration_equals_frame_count(tmp_path: Path) -> None:
    clock = FakeClock(DEMO_NOW)
    recorder = WavRecorder(tmp_path, clock=clock)
    recorder.open("CALL-2")
    for _ in range(10):
        recorder.write(caller=_frame(1), agent=_frame(2))
        clock.advance(0.02)
    path = recorder.close()
    assert path is not None
    params, samples = _read(path)
    assert params.framerate == 16000
    assert params.sampwidth == 2
    assert params.nframes == 10 * 320
    assert samples.shape == (10 * 320, 2)


@pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits")
def test_recorder_file_is_private(tmp_path: Path) -> None:
    recorder = WavRecorder(tmp_path, clock=FakeClock(DEMO_NOW))
    recorder.open("CALL-3")
    recorder.write(caller=_frame(1), agent=None)
    path = recorder.close()
    assert path is not None
    assert oct(path.stat().st_mode & 0o777) == "0o600"


def test_recorder_io_error_never_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    recorder = WavRecorder(tmp_path, clock=FakeClock(DEMO_NOW))
    recorder.open("CALL-4")

    def explode(_data: bytes) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(recorder._writer, "writeframes", explode)
    recorder.write(caller=_frame(1), agent=_frame(2))
    assert recorder.close() is not None


def test_recorder_without_open_is_a_noop(tmp_path: Path) -> None:
    recorder = WavRecorder(tmp_path, clock=FakeClock(DEMO_NOW))
    recorder.write(caller=_frame(1), agent=None)
    assert recorder.close() is None
