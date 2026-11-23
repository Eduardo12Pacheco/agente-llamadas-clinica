"""CallSession: the real-time voice pipeline (S27, S28, S29, S30, T13).

The session owns one telephony channel for one call: it reads inbound frames,
runs the VAD and turn detector, transcribes utterances, streams the graph's
reply sentences through TTS into the paced player, records per-stage latency and
closes the call with a summary. It never talks to a model or a database
directly; everything goes through the agent facade and the configured ports.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from clinic_voice_agent.application.ports import (
    RecorderPort,
    SttPort,
    TelephonyPort,
    TtsPort,
    VadPort,
)
from clinic_voice_agent.application.voice.consent import (
    ConsentDecision,
    ConsentFlow,
)
from clinic_voice_agent.application.voice.dtmf import DtmfCollector
from clinic_voice_agent.application.voice.events import (
    CallStateChanged,
    LatencyObserved,
    PolicyDecisionObserved,
    ToolCallObserved,
    TranscriptTurn,
    VoiceEvent,
)
from clinic_voice_agent.application.voice.player import Player
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.audio.framing import FrameAssembler
from clinic_voice_agent.domain.audio.metrics import LatencyAggregator, TurnLatency
from clinic_voice_agent.domain.audio.pcm import float32_to_pcm16, pcm16_to_float32
from clinic_voice_agent.domain.audio.resample import upsample2_stream
from clinic_voice_agent.domain.audio.turn import (
    BargeIn,
    TurnConfig,
    TurnDetector,
    Utterance,
)
from clinic_voice_agent.domain.clock import Clock
from clinic_voice_agent.domain.models import (
    AudioIn,
    DtmfIn,
    HangupIn,
    TextIn,
)
from clinic_voice_agent.domain.policy.redaction import redact
from clinic_voice_agent.locale import es_ec

FRAME_MS = 20
WINDOW_BYTES = 1024  # 512 samples of PCM16 at 16 kHz
TARGET_RATE = 16000
_END = object()


class VoiceAgentPort(Protocol):
    """The subset of ``ClinicVoiceAgent`` a voice session needs."""

    settings: Settings

    async def start(self) -> None: ...

    def start_call_with_id(
        self, call_id: str, *, channel: object, caller_label: str | None = None
    ) -> Any: ...

    def stream_respond(
        self,
        call_id: str,
        text: str,
        source: str = "text",
        confidence: float | None = None,
    ) -> AsyncIterator[Any]: ...

    async def decide_approval(
        self, approval_id: str, approve: bool, reason: str | None = None, actor: str = "operator"
    ) -> Any: ...

    async def expire_approval(self, approval_id: str) -> Any: ...

    async def end_call(self, call_id: str, reason: str = "hangup") -> Any: ...

    def attach(self, call_id: str) -> asyncio.Queue[Any]: ...

    def last_reply(self, call_id: str) -> Any | None: ...

    def observe(self, call_id: str, callback: Callable[[Any], None]) -> Callable[[], None]: ...

    def detach(self, call_id: str) -> None: ...

    def note_interrupted(self, call_id: str, spoken_prefix: str) -> None: ...

    def record_turn_latency(self, call_id: str, latency: Mapping[str, int]) -> None: ...

    def publish_event(self, type: str, call_id: str, data: Mapping[str, Any]) -> None: ...

    def audit_event(self, event: str, *, call_id: str, payload: Mapping[str, Any]) -> None: ...

    def note_recording(self, call_id: str, *, path: str | None, consent: bool | None) -> None: ...


@dataclass(frozen=True, slots=True)
class CallDependencies:
    """Everything a call session needs, injected (D4/D32)."""

    agent: VoiceAgentPort
    stt: SttPort
    tts: TtsPort
    vad: VadPort
    clock: Clock
    settings: Settings
    recorder: RecorderPort | None = None


@dataclass(frozen=True, slots=True)
class CallResult:
    """Outcome of one finished call."""

    call_id: str
    duration_ms: int
    turns: int
    end_reason: str
    latency: Mapping[str, Mapping[str, float]]
    summary: str = ""
    events: tuple[VoiceEvent, ...] = ()


@dataclass(slots=True)
class _QueuedTurn:
    source: str
    text: str | None
    pcm: bytes | None
    endpoint_ms: int
    t_end: float
    stt_ms: int = 0
    confidence: float | None = None


@dataclass(slots=True)
class _TurnBookkeeping:
    t_end: float
    first_audio_ms: int = 0
    tts_first_chunk_ms: int = 0
    spoke_anything: bool = False
    spoken_sentences: list[str] = field(default_factory=list)


class CallSession:
    """Run one live call over a ``TelephonyPort``."""

    def __init__(
        self,
        deps: CallDependencies,
        telephony: TelephonyPort,
        *,
        on_event: Callable[[Any], None] | None = None,
    ) -> None:
        self._deps = deps
        self._telephony = telephony
        self._on_event = on_event
        settings = deps.settings
        self._settings = settings
        self._turn_config = TurnConfig.from_settings(settings)
        self._detector = TurnDetector(self._turn_config)
        self._assembler = FrameAssembler(WINDOW_BYTES)
        self._dtmf = DtmfCollector(deps.clock)
        self._player: Player | None = None
        self._call_id = ""
        self._queue: asyncio.Queue[_QueuedTurn | object] = asyncio.Queue()
        self._followups: asyncio.Queue[Any] | None = None
        self._unsubscribe: Callable[[], None] | None = None
        self._events: list[VoiceEvent] = []
        self._state = "idle"
        self._identity_status = "anonymous"
        self._reader_task: asyncio.Task[None] | None = None
        self._watchdog_task: asyncio.Task[None] | None = None
        self._mark_tasks: set[asyncio.Task[None]] = set()
        self._turn_task: asyncio.Task[None] | None = None
        self._turn_loop_task: asyncio.Task[None] | None = None
        self._input_closed = asyncio.Event()
        self._turns_done = asyncio.Event()
        self._stopping = False
        self._finishing = False
        self._end_reason = "hangup"
        self._upsample_prev = 0.0
        self._book: _TurnBookkeeping | None = None
        self._turn_index = 0
        self._last_agent_done = 0.0
        self._reprompts = 0
        self._call_started = 0.0
        self._latencies: list[TurnLatency] = []
        self._caller_label: str | None = None
        self._recording_active = False
        self._recording_consent: bool | None = None

    # -- public API -------------------------------------------------------
    @property
    def events(self) -> list[VoiceEvent]:
        """Typed events observed during this call (for the CLI and tests)."""
        return list(self._events)

    async def run(self) -> CallResult:
        """Accept the call, hold the conversation and close it with a summary."""
        info = await self._telephony.start()
        self._call_id = info.call_id
        self._caller_label = info.caller_label
        agent = self._deps.agent
        await agent.start()
        handle = agent.start_call_with_id(
            info.call_id, channel=info.channel, caller_label=info.caller_label
        )
        self._followups = agent.attach(info.call_id)
        self._unsubscribe = agent.observe(info.call_id, self._dispatch_event)
        self._player = Player(
            self._telephony,
            self._deps.clock,
            self._telephony.wire_sample_rate,
            frame_ms=FRAME_MS,
            on_first_frame=self._on_first_frame,
            on_agent_frame=self._record_agent_frame,
            on_sentence_done=self._mark_sentence_done,
        )
        await self._player.start()
        started_at = self._deps.clock.now()
        self._call_started = self._deps.clock.monotonic()
        self._last_agent_done = self._call_started
        self._set_state("listening")
        self._reader_task = asyncio.create_task(self._read_loop(), name="call-reader")
        self._watchdog_task = asyncio.create_task(self._watchdog(), name="call-watchdog")
        try:
            if self._settings.recording_enabled and self._deps.recorder is not None:
                await self._run_consent()
            self._turn_loop_task = asyncio.create_task(self._turn_loop(), name="call-turns")
            await self._speak_text(handle.greeting, exempt=True)
            await self._player.drain()
            self._set_state("listening")
            self._last_agent_done = self._deps.clock.monotonic()
            self._notify_idle()
            await self._input_closed.wait()
            await self._turns_done.wait()
        finally:
            await self._shutdown()
            recording_path = self._finish_recording()
            if recording_path is not None:
                agent.note_recording(
                    info.call_id, path=recording_path, consent=self._recording_consent
                )
        summary = await agent.end_call(info.call_id, reason=self._end_reason)
        elapsed = self._deps.clock.now() - started_at
        return CallResult(
            call_id=info.call_id,
            duration_ms=max(0, int(elapsed.total_seconds() * 1000)),
            turns=len(self._latencies),
            end_reason=self._end_reason,
            latency=_summarize(self._latencies),
            summary=str(getattr(summary, "summary", "")),
            events=tuple(self._events),
        )

    # -- inbound ----------------------------------------------------------
    async def _read_loop(self) -> None:
        try:
            async for event in self._telephony.inbound():
                if self._stopping:
                    break
                if isinstance(event, AudioIn):
                    await self._handle_audio(event)
                elif isinstance(event, TextIn):
                    self._enqueue_turn(
                        _QueuedTurn(
                            source="text",
                            text=event.text,
                            pcm=None,
                            endpoint_ms=0,
                            t_end=self._deps.clock.monotonic(),
                        )
                    )
                elif isinstance(event, DtmfIn):
                    self._handle_dtmf(event.digit)
                elif isinstance(event, HangupIn):
                    self._end_reason = _end_reason(event.reason)
                    self._close_input()
                    return
        except asyncio.CancelledError:
            raise
        finally:
            self._close_input()

    async def _handle_audio(self, event: AudioIn) -> None:
        pcm = event.pcm16
        if self._telephony.wire_sample_rate != TARGET_RATE:
            samples = pcm16_to_float32(pcm)
            upsampled, self._upsample_prev = upsample2_stream(samples, self._upsample_prev)
            pcm = float32_to_pcm16(upsampled)
        recorder = self._deps.recorder
        if recorder is not None and self._recording_active:
            with contextlib.suppress(OSError, ValueError):
                recorder.write(caller=pcm, agent=None)
        for window in self._assembler.push(pcm):
            probabilities = self._deps.vad.feed(window)
            for probability in probabilities:
                digits_mode = self._identity_status in {
                    "collecting_cedula",
                    "confirming_cedula",
                }
                detector_events = self._detector.push(
                    probability,
                    window,
                    agent_speaking=bool(self._player and self._player.speaking),
                    digits_mode=digits_mode,
                )
                for detected in detector_events:
                    await self._handle_turn_event(detected, digits_mode)

    async def _handle_turn_event(self, event: Any, digits_mode: bool) -> None:
        if isinstance(event, BargeIn):
            await self._barge_in()
        elif isinstance(event, Utterance):
            endpoint_ms = (
                self._turn_config.digits_end_silence_windows
                if digits_mode
                else self._turn_config.end_silence_windows
            ) * self._turn_config.window_ms
            self._enqueue_turn(
                _QueuedTurn(
                    source="speech",
                    text=None,
                    pcm=event.pcm,
                    endpoint_ms=endpoint_ms,
                    t_end=self._deps.clock.monotonic(),
                )
            )

    def _handle_dtmf(self, digit: str) -> None:
        if self._identity_status not in {"collecting_cedula", "confirming_cedula"}:
            self._deps.agent.audit_event(
                "dtmf.ignored", call_id=self._call_id, payload={"digit": digit}
            )
            return
        complete = self._dtmf.add(digit)
        if complete is not None:
            self._enqueue_turn(
                _QueuedTurn(
                    source="dtmf",
                    text=complete,
                    pcm=None,
                    endpoint_ms=0,
                    t_end=self._deps.clock.monotonic(),
                )
            )

    def _enqueue_turn(self, turn: _QueuedTurn) -> None:
        if self._stopping:
            return
        self._queue.put_nowait(turn)

    # -- turn worker ------------------------------------------------------
    async def _turn_loop(self) -> None:
        try:
            while True:
                item = await self._queue.get()
                if item is _END:
                    return
                assert isinstance(item, _QueuedTurn)  # noqa: S101 - internal invariant
                self._turn_task = asyncio.create_task(self._process_turn(item))
                try:
                    await self._turn_task
                except asyncio.CancelledError:
                    if self._stopping:
                        return
                    # Barge-in: the queued utterance of the interruption follows.
                    self._set_state("listening")
                except Exception:
                    self._set_state("listening")
                finally:
                    self._turn_task = None
        finally:
            self._turns_done.set()

    async def _process_turn(  # noqa: PLR0911, PLR0912, PLR0915 - one linear pipeline
        self, item: _QueuedTurn
    ) -> None:
        clock = self._deps.clock
        agent = self._deps.agent
        self._set_state("thinking")
        text = item.text or ""
        confidence = item.confidence
        if item.pcm is not None:
            stt_started = clock.monotonic()
            transcript = await self._deps.stt.transcribe(item.pcm)
            item.stt_ms = max(0, int((clock.monotonic() - stt_started) * 1000))
            text = transcript.text.strip()
            confidence = transcript.avg_logprob or None
            if not text:
                self._set_state("listening")
                self._last_agent_done = clock.monotonic()
                self._notify_idle()
                return
        if not text:
            self._set_state("listening")
            return
        self._book = _TurnBookkeeping(t_end=item.t_end)
        agent.publish_event(
            "transcript.turn",
            self._call_id,
            {
                "role": "caller",
                "text": redact(text),
                "turn": self._turn_index,
                "source": item.source,
                "final": True,
            },
        )
        stream_started = clock.monotonic()
        first_chunk_ms: int | None = None
        async for chunk in agent.stream_respond(
            self._call_id, text, source=item.source, confidence=confidence
        ):
            sentence = str(getattr(chunk, "sentence", "") or "")
            if not sentence.strip() or self._book is None:
                continue
            if first_chunk_ms is None:
                first_chunk_ms = int((clock.monotonic() - stream_started) * 1000)
            if self._book.tts_first_chunk_ms == 0:
                audio = await self._deps.tts.synthesize(sentence)
                self._book.tts_first_chunk_ms = int((clock.monotonic() - item.t_end) * 1000)
            else:
                audio = await self._deps.tts.synthesize(sentence)
            if self._book is None:
                return
            self._book.spoken_sentences.append(sentence)
            self._book.spoke_anything = True
            self._set_state("speaking")
            if self._player is not None:
                await self._player.enqueue(audio, len(self._book.spoken_sentences) - 1)
        stream_elapsed_ms = int((clock.monotonic() - stream_started) * 1000)
        reply = agent.last_reply(self._call_id)
        if self._player is not None:
            await self._player.drain()
        self._record_latency(item, reply, first_chunk_ms, stream_elapsed_ms)
        self._turn_index += 1
        if reply is None:
            self._set_state("listening")
            self._last_agent_done = clock.monotonic()
            self._notify_idle()
            return
        pending = getattr(reply, "pending_approval", None)
        if pending:
            await self._wait_approval(pending)
            return
        if str(getattr(reply, "owner", "bot")) == "human":
            await self._handoff()
            return
        if bool(getattr(reply, "ended", False)):
            await self._request_end("goodbye")
            return
        self._set_state("listening")
        self._last_agent_done = clock.monotonic()
        self._notify_idle()

    def _record_latency(
        self, item: _QueuedTurn, reply: Any, first_chunk_ms: int | None, stream_elapsed_ms: int
    ) -> None:
        book = self._book
        if book is None or not book.spoke_anything:
            return
        llm_first = int(getattr(reply, "llm_first_token_ms", None) or first_chunk_ms or 0)
        llm_total = int(getattr(reply, "llm_total_ms", None) or stream_elapsed_ms)
        first_audio = book.first_audio_ms or book.tts_first_chunk_ms
        latency = TurnLatency(
            endpoint_ms=float(item.endpoint_ms),
            stt_ms=float(item.stt_ms),
            llm_first_token_ms=float(llm_first),
            llm_total_ms=float(llm_total),
            tts_first_chunk_ms=float(book.tts_first_chunk_ms),
            first_audio_ms=float(max(first_audio, item.stt_ms)),
        )
        self._latencies.append(latency)
        payload = {
            "endpoint_ms": int(latency.endpoint_ms),
            "stt_ms": int(latency.stt_ms),
            "llm_first_token_ms": int(latency.llm_first_token_ms),
            "llm_total_ms": int(latency.llm_total_ms),
            "tts_first_chunk_ms": int(latency.tts_first_chunk_ms),
            "first_audio_ms": int(latency.first_audio_ms),
            "perceived_ms": int(latency.perceived_ms),
        }
        self._deps.agent.record_turn_latency(self._call_id, payload)
        self._deps.agent.publish_event(
            "latency.turn",
            self._call_id,
            {"turn": self._turn_index, **payload},
        )
        self._book = None

    # -- recording consent ------------------------------------------------
    async def _run_consent(self) -> ConsentDecision:
        decision = await ConsentFlow().run(self)
        if decision.granted:
            recorder = self._deps.recorder
            if recorder is not None:
                recorder.open(self._call_id)
            self._recording_active = True
            self._recording_consent = True
            self._deps.agent.audit_event(
                "call.recording_started",
                call_id=self._call_id,
                payload={"consent": decision.mode},
            )
            self._deps.agent.note_recording(self._call_id, path=None, consent=True)
        else:
            self._recording_active = False
            self._recording_consent = False
            self._deps.agent.audit_event(
                "call.recording_declined",
                call_id=self._call_id,
                payload={"answer": redact(decision.answer) if decision.answer else ""},
            )
            self._deps.agent.note_recording(self._call_id, path=None, consent=False)
        return decision

    async def speak_consent(self, text: str) -> None:
        """Speak one deterministic consent prompt and wait for its audio."""
        await self._speak_text(text, exempt=True)
        if self._player is not None:
            await self._player.drain()

    async def listen_for_consent(self, timeout_s: float) -> str | None:
        """Consume one caller utterance during the consent window."""
        self._set_state("listening")
        clock = self._deps.clock
        getter = asyncio.create_task(self._queue.get())
        timer = asyncio.create_task(clock.sleep(timeout_s))
        done, _pending = await asyncio.wait({getter, timer}, return_when=asyncio.FIRST_COMPLETED)
        if getter in done:
            timer.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await timer
            item = getter.result()
        else:
            getter.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await getter
            return None
        if item is _END:
            self._queue.put_nowait(_END)
            return None
        if not isinstance(item, _QueuedTurn):
            return None
        if item.pcm is not None:
            transcript = await self._deps.stt.transcribe(item.pcm)
            return transcript.text.strip() or None
        return (item.text or "").strip() or None

    def _finish_recording(self) -> str | None:
        """Close the recorder and return the stored file name (never the full path)."""
        if not self._recording_active or self._deps.recorder is None:
            self._recording_active = False
            return None
        path = self._deps.recorder.close()
        self._recording_active = False
        if path is None:
            return None
        return path.name

    # -- approvals and handoff -------------------------------------------
    async def _wait_approval(self, pending: Mapping[str, Any]) -> None:
        self._set_state("on_hold")
        approval_id = str(pending.get("approval_id", ""))
        followup = await self._wait_followup(self._settings.approval_wait_s)
        if followup is not None:
            await self._speak_followup(followup)
            self._set_state("listening")
            self._last_agent_done = self._deps.clock.monotonic()
            self._notify_idle()
            return
        outcome = await self._deps.agent.expire_approval(approval_id)
        text = str(getattr(outcome, "spoken_text", "") or "")
        if text:
            await self._speak_text(text, exempt=True)
            if self._player is not None:
                await self._player.drain()
        if bool(getattr(outcome, "handoff", False)):
            await self._handoff()
            return
        self._set_state("listening")
        self._last_agent_done = self._deps.clock.monotonic()
        self._notify_idle()

    async def _wait_followup(self, seconds: float) -> Any | None:
        if self._followups is None:
            return None
        clock = self._deps.clock
        getter = asyncio.create_task(self._followups.get())
        timer = asyncio.create_task(clock.sleep(seconds))
        done, _pending = await asyncio.wait({getter, timer}, return_when=asyncio.FIRST_COMPLETED)
        if getter in done:
            timer.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await timer
            return getter.result()
        getter.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await getter
        return None

    async def _speak_followup(self, chunk: Any) -> None:
        sentence = str(getattr(chunk, "sentence", "") or "")
        if not sentence:
            return
        await self._speak_text(sentence, exempt=bool(getattr(chunk, "exempt", True)))
        if self._player is not None:
            await self._player.drain()
        while self._followups is not None and not self._followups.empty():
            extra = self._followups.get_nowait()
            text = str(getattr(extra, "sentence", "") or "")
            if text:
                await self._speak_text(text, exempt=True)
        if self._player is not None:
            await self._player.drain()

    async def _handoff(self) -> None:
        self._set_state("handoff")
        transferred = await self._telephony.transfer("300")
        if not transferred:
            await self._speak_text(es_ec.HANDOFF_NO_TRANSFER, exempt=True)
            if self._player is not None:
                await self._player.drain()
        await self._request_end("transferred" if transferred else "handoff")

    # -- playback helpers -------------------------------------------------
    async def _speak_text(self, text: str, *, exempt: bool = True) -> None:
        if not text.strip() or self._player is None:
            return
        self._deps.agent.publish_event(
            "transcript.turn",
            self._call_id,
            {
                "role": "agent",
                "text": redact(text),
                "turn": self._turn_index,
                "source": "speech",
                "final": True,
            },
        )
        self._set_state("speaking")
        audio = await self._deps.tts.synthesize(text)
        await self._player.enqueue(audio, 0)

    def _on_first_frame(self) -> None:
        if self._book is not None and self._book.first_audio_ms == 0:
            self._book.first_audio_ms = max(
                0, int((self._deps.clock.monotonic() - self._book.t_end) * 1000)
            )

    def _record_agent_frame(self, frame: bytes) -> None:
        recorder = self._deps.recorder
        if recorder is None or not self._recording_active:
            return
        with contextlib.suppress(OSError, ValueError):
            recorder.write(caller=None, agent=frame)

    def _mark_sentence_done(self, index: int) -> None:
        mark = getattr(self._telephony, "mark_sentence", None)
        if not callable(mark):
            return
        task = asyncio.create_task(mark(index))
        self._mark_tasks.add(task)
        task.add_done_callback(self._mark_tasks.discard)

    async def _barge_in(self) -> None:
        if self._player is None:
            return
        cut = await self._player.cancel()
        prefix = ""
        if self._book is not None:
            prefix = ". ".join(self._book.spoken_sentences[: cut.sentences_done])
        self._deps.agent.note_interrupted(self._call_id, prefix)
        self._deps.agent.audit_event(
            "call.barge_in",
            call_id=self._call_id,
            payload={"sentences_done": cut.sentences_done},
        )
        if self._turn_task is not None and not self._turn_task.done():
            self._turn_task.cancel()
        self._set_state("listening")

    # -- watchdog ---------------------------------------------------------
    async def _watchdog(self) -> None:
        clock = self._deps.clock
        try:
            while not self._stopping:
                await clock.sleep(0.1)
                if self._stopping:
                    return
                now = clock.monotonic()
                if now - self._call_started >= self._settings.max_call_s:
                    await self._max_duration()
                    return
                if self._identity_status in {"collecting_cedula", "confirming_cedula"}:
                    timeout = self._settings.no_speech_timeout_digits_s
                else:
                    timeout = self._settings.no_speech_timeout_s
                if (
                    self._state == "listening"
                    and not (self._player and self._player.speaking)
                    and now - self._last_agent_done >= timeout
                ):
                    await self._silence_timeout()
                    continue
                complete = self._dtmf.tick()
                if complete is not None:
                    self._enqueue_turn(
                        _QueuedTurn(
                            source="dtmf",
                            text=complete,
                            pcm=None,
                            endpoint_ms=0,
                            t_end=clock.monotonic(),
                        )
                    )
        except asyncio.CancelledError:
            raise

    async def _silence_timeout(self) -> None:
        if self._reprompts >= self._settings.max_reprompts:
            await self._speak_text(es_ec.CALL_SILENCE_GOODBYE, exempt=True)
            if self._player is not None:
                await self._player.drain()
            await self._request_end("silence_timeout")
            return
        self._reprompts += 1
        template = es_ec.CALL_REPROMPT_1 if self._reprompts == 1 else es_ec.CALL_REPROMPT_2
        await self._speak_text(template, exempt=True)
        if self._player is not None:
            await self._player.drain()
        self._set_state("listening")
        self._last_agent_done = self._deps.clock.monotonic()

    async def _max_duration(self) -> None:
        await self._speak_text(es_ec.CALL_MAX_DURATION, exempt=True)
        if self._player is not None:
            await self._player.drain()
        await self._request_end("max_duration")

    # -- lifecycle --------------------------------------------------------
    async def _request_end(self, reason: str) -> None:
        if self._finishing:
            return
        self._finishing = True
        self._end_reason = reason
        await self._telephony.hangup(reason)
        self._close_input()

    def _close_input(self) -> None:
        if not self._input_closed.is_set():
            self._input_closed.set()
            self._queue.put_nowait(_END)

    def _notify_idle(self) -> None:
        notify = getattr(self._telephony, "notify_idle", None)
        if callable(notify):
            notify()

    async def _shutdown(self) -> None:
        self._stopping = True
        if self._turn_task is not None and not self._turn_task.done():
            self._turn_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._turn_task
        for task in (self._reader_task, self._watchdog_task, self._turn_loop_task):
            if task is not None and not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
        for task in list(self._mark_tasks):
            task.cancel()
        if self._mark_tasks:
            await asyncio.gather(*self._mark_tasks, return_exceptions=True)
            self._mark_tasks.clear()
        if self._player is not None:
            await self._player.aclose()
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None
        self._deps.agent.detach(self._call_id)
        with contextlib.suppress(Exception):
            await self._telephony.aclose()
        self._set_state("ended")

    # -- events -----------------------------------------------------------
    def _set_state(self, state: str) -> None:
        if state == self._state:
            return
        self._state = state
        if self._call_id:
            self._deps.agent.publish_event("call.state", self._call_id, {"value": state})

    def _dispatch_event(self, event: Any) -> None:
        self._on_agent_event(event)
        if self._on_event is not None:
            self._on_event(event)

    def _on_agent_event(self, event: Any) -> None:
        kind = str(getattr(event, "type", ""))
        data = dict(getattr(event, "data", {}) or {})
        call_id = self._call_id
        if kind == "call.state":
            value = str(data.get("value", ""))
            if value:
                self._state = value
                self._events.append(
                    CallStateChanged(call_id=call_id, state=value, at=self._deps.clock.now())
                )
        elif kind == "transcript.turn" and data.get("text"):
            self._events.append(
                TranscriptTurn(
                    call_id=call_id,
                    role=str(data.get("role", "agent")),
                    text=str(data.get("text", "")),
                    turn=int(data.get("turn", 0) or 0),
                    source=str(data.get("source", "speech")),
                    redacted=True,
                )
            )
        elif kind == "tool.call":
            self._events.append(
                ToolCallObserved(
                    call_id=call_id,
                    name=str(data.get("name", "")),
                    decision=str(data.get("decision", "allow")),
                    rule=str(data.get("rule")) if data.get("rule") else None,
                    args=dict(data.get("args") or {}),
                )
            )
        elif kind == "policy.decision":
            self._events.append(
                PolicyDecisionObserved(
                    call_id=call_id,
                    tool=str(data.get("tool", "")),
                    decision=str(data.get("kind", data.get("decision", ""))),
                    reason_code=str(data.get("reason_code", "")),
                )
            )
        elif kind == "identity.state":
            self._identity_status = str(data.get("status", "anonymous"))
        elif kind == "latency.turn":
            self._events.append(
                LatencyObserved(
                    call_id=call_id,
                    turn=int(data.get("turn", 0) or 0),
                    endpoint_ms=int(data.get("endpoint_ms", 0) or 0),
                    stt_ms=int(data.get("stt_ms", 0) or 0),
                    llm_first_token_ms=int(data.get("llm_first_token_ms", 0) or 0),
                    llm_total_ms=int(data.get("llm_total_ms", 0) or 0),
                    tts_first_chunk_ms=int(data.get("tts_first_chunk_ms", 0) or 0),
                    first_audio_ms=int(data.get("first_audio_ms", 0) or 0),
                )
            )


def _end_reason(reason: str) -> str:
    if reason in {"eof", "caller_hangup", "script_ended", "operator_hangup", "hangup"}:
        return "hangup"
    return reason


def _summarize(latencies: list[TurnLatency]) -> dict[str, dict[str, float]]:
    aggregator = LatencyAggregator()
    for latency in latencies:
        aggregator.add(latency)
    return aggregator.summary()


__all__ = ["CallDependencies", "CallResult", "CallSession", "VoiceAgentPort"]
