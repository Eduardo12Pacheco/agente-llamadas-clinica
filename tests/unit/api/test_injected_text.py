"""InjectedTextTelephony scenario contract (T14)."""

from __future__ import annotations

import pytest

from clinic_voice_agent.adapters.telephony.injected_text import InjectedTextTelephony
from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock
from clinic_voice_agent.domain.models import HangupIn, TextIn


async def test_lines_are_injected_after_idle_then_hangup() -> None:
    telephony = InjectedTextTelephony(["uno", "dos"], FakeClock(DEMO_NOW))
    info = await telephony.start()
    assert info.channel.value == "scripted"
    iterator = telephony.inbound()

    first = await iterator.__anext__()
    assert isinstance(first, TextIn)
    assert first.text == "uno"
    telephony.notify_idle()
    second = await iterator.__anext__()
    assert isinstance(second, TextIn)
    assert second.text == "dos"
    telephony.notify_idle()
    final = await iterator.__anext__()
    assert isinstance(final, HangupIn)
    with pytest.raises(StopAsyncIteration):
        await iterator.__anext__()


async def test_hangup_stops_the_script() -> None:
    telephony = InjectedTextTelephony(["uno"], FakeClock(DEMO_NOW))
    await telephony.start()
    await telephony.hangup("hangup")
    iterator = telephony.inbound()
    event = await iterator.__anext__()
    assert isinstance(event, HangupIn)
