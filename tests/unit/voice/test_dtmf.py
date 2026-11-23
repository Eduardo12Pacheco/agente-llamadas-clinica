"""DTMF collector for the identity flow (T13, S28)."""

from __future__ import annotations

import pytest

from clinic_voice_agent.application.voice.dtmf import DtmfCollector
from clinic_voice_agent.domain.clock import DEMO_NOW
from tests.support.clocks import VirtualClock


def _collector() -> tuple[DtmfCollector, VirtualClock]:
    clock = VirtualClock(DEMO_NOW)
    return DtmfCollector(clock), clock


async def test_ten_digits_flush_the_sequence() -> None:
    collector, _clock = _collector()
    for digit in "2801234564"[:-1]:
        assert collector.add(digit) is None
    assert collector.add("4") == "2801234564"
    assert collector.buffer == ""


async def test_hash_flushes_a_partial_sequence() -> None:
    collector, _clock = _collector()
    for digit in "28":
        collector.add(digit)
    assert collector.add("#") == "28"


async def test_star_resets_the_buffer() -> None:
    collector, _clock = _collector()
    collector.add("2")
    assert collector.add("*") is None
    assert collector.buffer == ""


async def test_inter_digit_timeout_flushes() -> None:
    collector, clock = _collector()
    collector.add("2")
    collector.add("8")
    await clock.run_for(7.9)
    assert collector.tick() is None
    await clock.run_for(0.2)
    assert collector.tick() == "28"
    assert collector.tick() is None


async def test_unsupported_digits_raise() -> None:
    collector, _clock = _collector()
    with pytest.raises(ValueError, match="DTMF"):
        collector.add("a")
