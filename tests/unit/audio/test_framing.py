"""Frame assembly for arbitrary audio chunks (S21)."""

from __future__ import annotations

import pytest

from clinic_voice_agent.domain.audio.framing import FrameAssembler


def test_assembler_emits_only_complete_frames() -> None:
    assembler = FrameAssembler(640)
    assert assembler.push(b"a" * 320) == []
    assert assembler.buffered_bytes == 320
    frames = assembler.push(b"b" * 960)
    assert len(frames) == 2
    assert frames[0] == b"a" * 320 + b"b" * 320
    assert frames[1] == b"b" * 640
    assert assembler.buffered_bytes == 0


def test_assembler_handles_tiny_chunks() -> None:
    assembler = FrameAssembler(4)
    emitted: list[bytes] = []
    for chunk in (b"ab", b"c", b"defg", b"hi"):
        emitted.extend(assembler.push(chunk))
    assert emitted == [b"abcd", b"efgh"]
    assert assembler.buffered_bytes == 1


def test_assembler_flush_pads_and_is_idempotent() -> None:
    assembler = FrameAssembler(4)
    assembler.push(b"ab")
    assert assembler.flush() == [b"ab\x00\x00"]
    assert assembler.buffered_bytes == 0
    assert assembler.flush() == []


def test_assembler_flush_without_padding_drops_the_remainder() -> None:
    assembler = FrameAssembler(4)
    assembler.push(b"abc")
    assert assembler.flush(pad=False) == []
    assert assembler.buffered_bytes == 0


def test_assembler_rejects_invalid_frame_sizes() -> None:
    with pytest.raises(ValueError, match="positive even"):
        FrameAssembler(0)
    with pytest.raises(ValueError, match="positive even"):
        FrameAssembler(3)


def test_assembler_exposes_its_frame_size() -> None:
    assert FrameAssembler(640).frame_bytes == 640
