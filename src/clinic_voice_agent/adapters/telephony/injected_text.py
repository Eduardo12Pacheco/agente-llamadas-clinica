"""Text-only scripted telephony used by simulator scenarios (T14)."""

from __future__ import annotations

import asyncio
import contextlib
import uuid
from collections.abc import AsyncIterator, Sequence

from clinic_voice_agent.domain.clock import Clock
from clinic_voice_agent.domain.models import (
    CallInfo,
    ChannelKind,
    HangupIn,
    InboundEvent,
    TextIn,
)

IDLE_TIMEOUT_S = 60.0


class InjectedTextTelephony:
    """Play caller lines without audio, after the previous agent reply (T14).

    ``notify_idle`` is called by the session whenever it returns to listening,
    so the next line is only injected after the agent finished its turn. This
    is the channel used by the simulator scenarios and the eval runner.
    """

    channel = ChannelKind.SCRIPTED
    wire_sample_rate = 16000
    supports_dtmf = False

    def __init__(
        self,
        lines: Sequence[str],
        clock: Clock,
        *,
        pause_ms: int = 0,
        caller_label: str = "scenario",
        call_id: str | None = None,
    ) -> None:
        self._lines = [line for line in lines if line.strip()]
        self._clock = clock
        self._pause_ms = max(0, pause_ms)
        self._caller_label = caller_label
        self._call_id = call_id
        self._idle = asyncio.Event()
        self._closed = False
        self._started = False
        self.sent: list[str] = []

    async def start(self) -> CallInfo:
        """Return the scenario call identity."""
        self._started = True
        return CallInfo(
            call_id=self._call_id or str(uuid.uuid4()),
            channel=self.channel,
            caller_label=self._caller_label,
            started_at=self._clock.now(),
        )

    async def inbound(self) -> AsyncIterator[InboundEvent]:
        """Inject each caller line after the agent went idle, then hang up."""
        if not self._started:
            raise RuntimeError("start() must be awaited before inbound()")
        for index, line in enumerate(self._lines):
            if index:
                if self._pause_ms:
                    await self._clock.sleep(self._pause_ms / 1000.0)
                try:
                    await asyncio.wait_for(self._idle.wait(), IDLE_TIMEOUT_S)
                except TimeoutError:
                    yield HangupIn(reason="scenario_timeout")
                    return
                self._idle.clear()
            if self._closed:
                break
            self.sent.append(line)
            yield TextIn(text=line)
        if not self._closed:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._idle.wait(), IDLE_TIMEOUT_S)
        yield HangupIn(reason="script_ended")

    def notify_idle(self) -> None:
        """Mark that the agent finished its reply and the next line may go."""
        self._idle.set()

    async def send_audio(self, frame_pcm16: bytes) -> None:
        """Text scenario: agent audio is intentionally discarded."""
        del frame_pcm16

    async def clear_playback(self) -> None:
        """No audio is buffered on this channel."""

    async def transfer(self, target: str) -> bool:
        """No human leg in the simulator; the session speaks the fallback."""
        del target
        return False

    async def hangup(self, reason: str) -> None:
        """Stop injecting further lines."""
        del reason
        self._closed = True
        self._idle.set()

    async def aclose(self) -> None:
        """Release the scenario channel."""
        self._closed = True
        self._idle.set()


__all__ = ["InjectedTextTelephony"]
