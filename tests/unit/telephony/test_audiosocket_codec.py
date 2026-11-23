"""AudioSocket frame codec and handshake tests (D14, T15)."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from clinic_voice_agent.adapters.telephony.audiosocket import (
    MAX_PAYLOAD_BYTES,
    FrameDecoder,
    FrameError,
    encode_frame,
    parse_handshake,
)

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "audiosocket"
HANDSHAKE_UUID = "40325ec2-5efd-4bd3-805f-53576e581d13"


def test_handshake_frame_matches_the_documented_hex() -> None:
    payload = bytes.fromhex("40325ec25efd4bd3805f53576e581d13")
    frame = encode_frame(0x01, payload)
    assert frame[:3] == bytes.fromhex("01 0010")
    assert frame[3:] == payload
    # Documented in D14: 01 0010 40325ec2…1d13
    assert frame.hex().startswith("01001040325ec25efd4bd3805f53576e581d13")


def test_terminator_frame_is_two_zero_length_bytes() -> None:
    assert encode_frame(0x00) == b"\x00\x00\x00"
    assert (FIXTURES / "terminator.bin").read_bytes() == encode_frame(0x00)


def test_decoder_handles_arbitrary_chunk_boundaries() -> None:
    blob = (FIXTURES / "handshake.bin").read_bytes() + (FIXTURES / "audio_20ms.bin").read_bytes()
    decoder = FrameDecoder()
    frames: list[tuple[int, bytes]] = []
    for index in range(0, len(blob), 5):
        frames.extend(decoder.feed(blob[index : index + 5]))
    assert [kind for kind, _ in frames] == [0x01, 0x10]
    assert len(frames[1][1]) == 320
    assert decoder.buffered_bytes == 0


def test_decoder_keeps_partial_frames() -> None:
    decoder = FrameDecoder()
    blob = (FIXTURES / "audio_20ms.bin").read_bytes()
    assert decoder.feed(blob[:10]) == []
    assert decoder.buffered_bytes == 10
    frames = decoder.feed(blob[10:])
    assert len(frames) == 1
    assert decoder.buffered_bytes == 0


def test_decoder_rejects_oversized_payloads() -> None:
    decoder = FrameDecoder()
    with pytest.raises(FrameError):
        decoder.feed((FIXTURES / "oversized_header.bin").read_bytes())


def test_encode_frame_rejects_invalid_kind_and_payload() -> None:
    with pytest.raises(FrameError):
        encode_frame(256)
    with pytest.raises(FrameError):
        encode_frame(-1)
    with pytest.raises(FrameError):
        encode_frame(0x10, b"\x00" * (MAX_PAYLOAD_BYTES + 1))


def test_parse_handshake_validates_uuid() -> None:
    handshake = parse_handshake(0x01, bytes.fromhex("40325ec25efd4bd3805f53576e581d13"))
    assert handshake.call_id == HANDSHAKE_UUID
    with pytest.raises(FrameError):
        parse_handshake(0x10, bytes(16))
    with pytest.raises(FrameError):
        parse_handshake(0x01, b"short")


def test_header_is_big_endian_length() -> None:
    frame = encode_frame(0x10, b"\x01\x02")
    assert struct.unpack(">BH", frame[:3]) == (0x10, 2)
