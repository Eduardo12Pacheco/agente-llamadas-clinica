"""In-process scripted caller used by tests and the offline demo (S30)."""

from __future__ import annotations

import asyncio
import contextlib
import uuid
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Literal

from clinic_voice_agent.adapters.audio.fake_tts import FakeTts
from clinic_voice_agent.domain.audio.pcm import frame_size_bytes, split_frames
from clinic_voice_agent.domain.clock import Clock
from clinic_voice_agent.domain.models import (
    AudioIn,
    CallInfo,
    ChannelKind,
    DtmfIn,
    HangupIn,
    InboundEvent,
    TextIn,
)

FRAME_BYTES = frame_size_bytes(16000, 20)
FRAME_S = 0.02


@dataclass(frozen=True, slots=True)
class Say:
    """The caller says text (emits ``TextIn`` + audio) or plays raw PCM16."""

    text: str | None = None
    pcm: bytes | None = None

    def __post_init__(self) -> None:
        if (self.text is None) == (self.pcm is None):
            raise ValueError("Say requires exactly one of text or pcm")


@dataclass(frozen=True, slots=True)
class Pause:
    """Silence for ``ms`` milliseconds."""

    ms: int


@dataclass(frozen=True, slots=True)
class Dtmf:
    """The caller presses a sequence of DTMF digits."""

    digits: str


@dataclass(frozen=True, slots=True)
class Hangup:
    """The caller hangs up."""

    reason: str = "caller_hangup"


@dataclass(frozen=True, slots=True)
class Wait:
    """Wait until the agent finished playback (``until="agent_done"``)."""

    until: Literal["agent_done"] = "agent_done"


CallerAction = Say | Pause | Dtmf | Hangup | Wait
_SENTINEL: None = None


class ScriptedCaller:
    """Play a list of caller actions through the ``TelephonyPort`` contract."""

    channel = ChannelKind.SCRIPTED
    wire_sample_rate = 16000
    supports_dtmf = True

    def __init__(
        self,
        actions: Sequence[CallerAction],
        clock: Clock,
        *,
        tts: FakeTts | None = None,
        caller_label: str = "scripted-caller",
    ) -> None:
        self._actions = list(actions)
        self._clock = clock
        self._tts = tts or FakeTts(clock)
        self._caller_label = caller_label
        self._queue: asyncio.Queue[InboundEvent | None] | None = None
        self._producer: asyncio.Task[None] | None = None
        self._agent_done = asyncio.Event()
        self._closed = False
        self._started = False
        self._info: CallInfo | None = None
        self.sent_frames: list[bytes] = []
        self.cleared = 0
        self.transfers: list[str] = []
        self.hangup_reason: str | None = None

    @property
    def started(self) -> bool:
        return self._started

    async def start(self) -> CallInfo:
        """Start the producer task and return the call metadata."""
        if self._started and self._info is not None:
            return self._info
        self._started = True
        self._queue = asyncio.Queue()
        self._info = CallInfo(
            call_id=f"scripted-{uuid.uuid4()}",
            channel=self.channel,
            caller_label=self._caller_label,
            started_at=self._clock.now(),
        )
        self._producer = asyncio.create_task(self._produce(), name="scripted-caller")
        return self._info

    def inbound(self) -> AsyncIterator[InboundEvent]:
        """Yield caller events until hangup; starts the caller when needed."""
        return self._iterate()

    async def _iterate(self) -> AsyncIterator[InboundEvent]:
        if self._queue is None:
            await self.start()
        queue = self._require_queue()
        while True:
            event = await queue.get()
            if event is _SENTINEL:
                return
            if event is None:
                return
            yield event

    async def send_audio(self, frame_pcm16: bytes) -> None:
        """Record one agent playback frame; reject a wrong frame size."""
        if len(frame_pcm16) != FRAME_BYTES:
            raise ValueError(
                f"frame must be exactly {FRAME_BYTES} bytes at {self.wire_sample_rate} Hz"
            )
        self.sent_frames.append(frame_pcm16)

    async def clear_playback(self) -> None:
        self.cleared += 1

    async def transfer(self, target: str) -> bool:
        self.transfers.append(target)
        return True

    async def hangup(self, reason: str) -> None:
        """Terminate ``inbound()`` with a ``HangupIn`` event."""
        if self._closed:
            return
        self._closed = True
        self.hangup_reason = reason
        await self._stop_producer()
        if self._queue is not None:
            self._queue.put_nowait(HangupIn(reason=reason))
            self._queue.put_nowait(_SENTINEL)

    async def aclose(self) -> None:
        """Release the producer task without emitting another event (idempotent)."""
        if not self._closed:
            self._closed = True
            await self._stop_producer()
            if self._queue is not None:
                self._queue.put_nowait(_SENTINEL)

    def notify_agent_done(self) -> None:
        """Wake a ``Wait(until="agent_done")`` action."""
        self._agent_done.set()

    async def _stop_producer(self) -> None:
        if self._producer is not None and not self._producer.done():
            self._producer.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._producer

    async def _produce(self) -> None:
        try:
            for action in self._actions:
                if self._closed:
                    return
                await self._run(action)
            if not self._closed:
                self._closed = True
                self.hangup_reason = "script_ended"
                queue = self._require_queue()
                queue.put_nowait(HangupIn(reason="script_ended"))
                queue.put_nowait(_SENTINEL)
        except asyncio.CancelledError:
            raise

    async def _run(self, action: CallerAction) -> None:
        if isinstance(action, Say):
            await self._say(action)
        elif isinstance(action, Pause):
            await self._clock.sleep(action.ms / 1000.0)
        elif isinstance(action, Dtmf):
            for digit in action.digits:
                self._emit(DtmfIn(digit=digit))
        elif isinstance(action, Hangup):
            self.hangup_reason = action.reason
            self._emit(HangupIn(reason=action.reason))
            self._emit(_SENTINEL)
            self._closed = True
        elif isinstance(action, Wait):
            if action.until != "agent_done":
                raise ValueError(f"unsupported wait target: {action.until}")
            while not self._closed and not self._agent_done.is_set():
                await self._clock.sleep(FRAME_S)
        else:  # pragma: no cover - exhaustive union guard
            raise TypeError(f"unsupported action: {action!r}")

    async def _say(self, action: Say) -> None:
        pcm = action.pcm
        if action.text is not None:
            self._emit(TextIn(text=action.text))
            pcm = (await self._tts.synthesize(action.text)).pcm16
        if pcm is None:
            raise ValueError("Say action has no audio")
        for frame in split_frames(pcm, FRAME_BYTES):
            if self._closed:
                return
            self._emit(AudioIn(pcm16=frame))
            await self._clock.sleep(FRAME_S)

    def _emit(self, event: InboundEvent | None) -> None:
        self._require_queue().put_nowait(event)

    def _require_queue(self) -> asyncio.Queue[InboundEvent | None]:
        if self._queue is None:
            raise RuntimeError("scripted caller has not been started")
        return self._queue


__all__ = ["CallerAction", "Dtmf", "Hangup", "Pause", "Say", "ScriptedCaller", "Wait"]
