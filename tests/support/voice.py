"""Voice-session test helpers: a controllable telephony channel and a fake VAD."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator

from clinic_voice_agent.domain.clock import Clock
from clinic_voice_agent.domain.models import (
    CallInfo,
    ChannelKind,
    DtmfIn,
    HangupIn,
    InboundEvent,
    TextIn,
)


class ControlledTelephony:
    """A TelephonyPort driven directly by the test (no clock, no hardware)."""

    channel = ChannelKind.SCRIPTED
    wire_sample_rate = 16000
    supports_dtmf = True

    def __init__(
        self,
        *,
        channel: ChannelKind = ChannelKind.SCRIPTED,
        wire_sample_rate: int = 16000,
        transfer_ok: bool = False,
        on_first_send: object | None = None,
    ) -> None:
        self.channel = channel
        self.wire_sample_rate = wire_sample_rate
        self._transfer_ok = transfer_ok
        self._on_first_send = on_first_send
        self._clock: Clock | None = None
        self._queue: asyncio.Queue[InboundEvent | None] = asyncio.Queue()
        self._started = False
        self._closed = False
        self._info: CallInfo | None = None
        self.sent_frames: list[bytes] = []
        self.cleared = 0
        self.transfer_attempts: list[str] = []
        self.hangup_reason: str | None = None

    def bind_clock(self, clock: Clock) -> None:
        self._clock = clock

    async def start(self) -> CallInfo:
        if self._info is not None:
            return self._info
        self._started = True
        now = self._clock.now() if self._clock is not None else None
        if now is None:
            from datetime import UTC, datetime  # noqa: PLC0415 - test helper only

            now = datetime.now(UTC)
        self._info = CallInfo(
            call_id=f"ctl-{uuid.uuid4()}",
            channel=self.channel,
            caller_label="controlled",
            started_at=now,
        )
        return self._info

    def push(self, event: InboundEvent | None) -> None:
        self._queue.put_nowait(event)

    def push_text(self, text: str) -> None:
        self.push(TextIn(text=text))

    def push_dtmf(self, digits: str) -> None:
        for digit in digits:
            self.push(DtmfIn(digit=digit))

    async def inbound(self) -> AsyncIterator[InboundEvent]:
        if not self._started:
            await self.start()
        while True:
            event = await self._queue.get()
            if event is None:
                return
            yield event

    async def send_audio(self, frame_pcm16: bytes) -> None:
        expected = 320 if self.wire_sample_rate == 8000 else 640
        if len(frame_pcm16) != expected:
            raise ValueError(f"frame must be {expected} bytes")
        if not self.sent_frames and callable(self._on_first_send):
            self._on_first_send()
        self.sent_frames.append(frame_pcm16)

    async def clear_playback(self) -> None:
        self.cleared += 1

    async def transfer(self, target: str) -> bool:
        self.transfer_attempts.append(target)
        return self._transfer_ok

    async def hangup(self, reason: str) -> None:
        if self._closed:
            return
        self._closed = True
        self.hangup_reason = reason
        self._queue.put_nowait(HangupIn(reason=reason))
        self._queue.put_nowait(None)

    async def aclose(self) -> None:
        self._closed = True
        self._queue.put_nowait(None)


class ScriptedVad:
    """Deterministic VAD: loud windows for non-silent PCM, silence otherwise."""

    def __init__(self, threshold: int = 200) -> None:
        self._threshold = threshold
        self.consumed = 0

    def feed(self, pcm16_16k: bytes) -> list[float]:
        self.consumed += 1
        loud = any(abs(value) > self._threshold for value in pcm16_16k)
        return [1.0 if loud else 0.0]

    def reset(self) -> None:
        self.consumed = 0


def tone_frames(ms: int, *, sample_rate: int = 16000, amplitude: int = 6000) -> list[bytes]:
    """Return ``ms`` of a loud square-ish tone split in 20 ms frames."""
    import numpy as np  # noqa: PLC0415

    from clinic_voice_agent.domain.audio.pcm import frame_size_bytes  # noqa: PLC0415

    frame_bytes = frame_size_bytes(sample_rate, 20)
    samples_per_frame = frame_bytes // 2
    frames: list[bytes] = []
    for index in range(max(1, ms // 20)):
        t = np.arange(samples_per_frame, dtype=np.float64) + index * samples_per_frame
        signal = amplitude * np.sin(2 * np.pi * 220.0 * t / sample_rate)
        frames.append(signal.astype("<i2").tobytes())
    return frames


def silence_frames(ms: int, *, sample_rate: int = 16000) -> list[bytes]:
    from clinic_voice_agent.domain.audio.pcm import frame_size_bytes  # noqa: PLC0415

    return [bytes(frame_size_bytes(sample_rate, 20)) for _ in range(max(1, ms // 20))]


async def drive(
    clock: object, task: asyncio.Task[object], *, step: float = 0.05, limit: float = 60.0
) -> None:
    """Advance a virtual clock until ``task`` finishes or the limit is reached."""
    elapsed = 0.0
    while not task.done() and elapsed < limit:
        await clock.run_for(step)  # type: ignore[attr-defined]
        await asyncio.sleep(0.001)
        elapsed += step
    if not task.done():
        task.cancel()
        raise AssertionError("session did not finish within the virtual time limit")


def scripted_lines(path: object, patient_id: str = "P0003") -> list[str]:
    """Resolve the demo caller script placeholders for one patient."""
    from pathlib import Path  # noqa: PLC0415

    from clinic_voice_agent.adapters.persistence.db import (  # noqa: PLC0415
        engine_scope,
        upgrade_to_head,
    )
    from clinic_voice_agent.adapters.persistence.repositories import (  # noqa: PLC0415
        PatientRepository,
    )
    from clinic_voice_agent.adapters.persistence.seed import seed_demo  # noqa: PLC0415
    from clinic_voice_agent.config import Settings  # noqa: PLC0415
    from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock  # noqa: PLC0415
    from clinic_voice_agent.domain.speech.datetime_es import birthdate_to_words  # noqa: PLC0415
    from clinic_voice_agent.domain.speech.numbers import cedula_to_words  # noqa: PLC0415

    lines: list[str] = []
    for raw in Path(str(path)).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        lines.append(line)
    # Build a throwaway home to read the seeded patient.
    import tempfile  # noqa: PLC0415

    with (
        tempfile.TemporaryDirectory(prefix="clinic-lines-") as tmp,
        engine_scope(Path(tmp)) as engine,
    ):
        settings = Settings(home=Path(tmp), demo=True, embed_provider="fake", synthetic_data=True)
        upgrade_to_head(settings.data_dir)
        seed_demo(engine, FakeClock(DEMO_NOW))
        patient = PatientRepository(engine).get(patient_id)
        assert patient is not None
        values = {
            "patient_id": patient.id,
            "first_name": patient.full_name.split()[0],
            "cedula_digits": patient.cedula,
            "cedula_words": cedula_to_words(patient.cedula),
            "dob_digits": patient.birth_date.isoformat(),
            "dob_words": birthdate_to_words(patient.birth_date),
        }
    return [line.format_map(values) for line in lines]


__all__ = [
    "ControlledTelephony",
    "ScriptedVad",
    "drive",
    "scripted_lines",
    "silence_frames",
    "tone_frames",
]
