"""Public SDK facade: ``ClinicVoiceAgent`` (S1, T9).

The facade is the only entry point an embedding application needs: it wires
the compiled graph, opens the SQLite checkpointer, runs one caller turn at a
time, persists traces/turns, exposes approvals and closes the call with a
P0-P2 summary.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, cast

from langchain_core.messages import HumanMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from clinic_voice_agent.application.decisions import build_turn_decisions
from clinic_voice_agent.application.graph.builder import build_graph
from clinic_voice_agent.application.graph.context import (
    CallRuntime,
    FilterValues,
    ReplySink,
)
from clinic_voice_agent.application.graph.state import (
    identity_from_dict,
    initial_state,
)
from clinic_voice_agent.application.ports import (
    ChatModelPort,
    EventBus,
    KnowledgeSearchPort,
    TraceRepository,
)
from clinic_voice_agent.application.services import ServiceBundle
from clinic_voice_agent.application.services.approvals import (
    ApprovalError,
    ApprovalNotFound,
)
from clinic_voice_agent.application.services.summary import CallSummaryInput, SummaryService
from clinic_voice_agent.application.tools.impl import ToolExecutor
from clinic_voice_agent.application.trace import TraceRecorder
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.clinic import (
    CLINIC_EMAIL,
    CLINIC_NAME,
    CLINIC_PHONE,
    CLINIC_WEBSITE,
    CLINIC_WHATSAPP,
    EMERGENCY_PHONE,
    INTERNAL_ESCALATION_PHONE,
)
from clinic_voice_agent.domain.clock import Clock
from clinic_voice_agent.domain.identity import IdentityStatus
from clinic_voice_agent.domain.models import ChannelKind, Event, TraceRecord
from clinic_voice_agent.domain.policy.output_filter import SAFE_FALLBACK
from clinic_voice_agent.domain.policy.redaction import redact
from clinic_voice_agent.domain.speech.datetime_es import part_of_day_greeting
from clinic_voice_agent.locale import es_ec

Source = Literal["speech", "dtmf", "text"]

# Checkpointed state stores this enum as a msgpack extension type; listing it
# explicitly keeps the serializer from warning about an unregistered type and
# keeps the state readable when LangGraph enables its strict allowlist.
CHECKPOINT_MSGPACK_TYPES: tuple[type, ...] = (ChannelKind,)


class CallNotFound(LookupError):
    """The call id is unknown to this facade instance."""


@dataclass(frozen=True, slots=True)
class AgentPorts:
    """Optional overrides supplied by the composition root or an embedder."""

    chat_model: ChatModelPort | None = None
    clock: Clock | None = None
    services: ServiceBundle | None = None
    knowledge: KnowledgeSearchPort | None = None
    event_bus: EventBus | None = None
    traces: TraceRepository | None = None


@dataclass(frozen=True, slots=True)
class TurnInput:
    """One caller turn as delivered by a channel."""

    text: str
    source: Source = "text"
    confidence: float | None = None


@dataclass(frozen=True, slots=True)
class CallHandle:
    """Result of starting a call."""

    call_id: str
    greeting: str
    channel: str
    started_at: datetime


@dataclass(frozen=True, slots=True)
class CallEvent:
    """A typed event observed during one turn."""

    type: str
    call_id: str
    data: Mapping[str, Any]
    at: datetime


@dataclass(frozen=True, slots=True)
class AgentChunk:
    """One sentence produced by ``stream_respond``."""

    sentence: str
    exempt: bool = False
    final: bool = False


@dataclass(frozen=True, slots=True)
class AgentReply:
    """Result of one caller turn."""

    text: str
    spoken_text: str
    events: tuple[CallEvent, ...] = ()
    owner: str = "bot"
    ended: bool = False
    pending_approval: Mapping[str, Any] | None = None
    llm_first_token_ms: int | None = None
    llm_total_ms: int | None = None


@dataclass(frozen=True, slots=True)
class ApprovalOutcome:
    """Result of an operator decision over a pending approval."""

    approval_id: str
    status: str
    spoken_text: str
    resumed: bool
    owner: str = "bot"
    handoff: bool = False


@dataclass(frozen=True, slots=True)
class CallSummary:
    """Result of ending a call."""

    call_id: str
    duration_ms: int
    end_reason: str
    summary: str
    owner: str = "closed"
    ticket_id: str | None = None


@dataclass(slots=True)
class _CallContext:
    call_id: str
    channel: str
    started_at: datetime
    caller_label: str | None = None
    model_cache: list[Any] = field(default_factory=list)
    filter_state: FilterValues = field(default_factory=FilterValues)
    next_turn: int = 0
    tools_used: list[str] = field(default_factory=list)
    identity_status: str = "anonymous"
    last_reply: AgentReply | None = None
    pending_interrupted: dict[str, Any] | None = None
    followups: asyncio.Queue[AgentChunk] = field(default_factory=asyncio.Queue)


class _EventCollector:
    """Small in-process EventBus that also returns the events to the caller."""

    def __init__(
        self,
        call_id: str,
        clock: Clock,
        mirror: EventBus | None = None,
        observers: Sequence[Callable[[CallEvent], None]] = (),
    ) -> None:
        self._call_id = call_id
        self._clock = clock
        self._mirror = mirror
        self._observers = tuple(observers)
        self.events: list[CallEvent] = []

    def emit(self, type: str, call_id: str | None, data: Mapping[str, Any]) -> int:
        event = CallEvent(
            type=type,
            call_id=call_id or self._call_id,
            data=dict(data),
            at=self._clock.now(),
        )
        self.events.append(event)
        if self._mirror is not None:
            self._mirror.emit(type, event.call_id, event.data)
        for observer in self._observers:
            observer(event)
        return len(self.events)

    async def subscribe(
        self, call_id: str | None, last_event_id: int | None
    ) -> AsyncIterator[Event]:
        del call_id, last_event_id
        return
        yield  # pragma: no cover - unreachable, keeps this an async generator


class _QueueSink:
    """Reply sink that turns streamed sentences into an async queue."""

    _DONE = object()

    def __init__(self, queue: asyncio.Queue[Any]) -> None:
        self._queue = queue

    async def emit_sentence(self, text: str, *, exempt: bool = False, final: bool = False) -> None:
        await self._queue.put(AgentChunk(sentence=text, exempt=exempt, final=final))

    async def emit_blocked(self, reason: str) -> None:
        del reason

    async def close(self) -> None:
        await self._queue.put(self._DONE)

    def done_marker(self) -> object:
        return self._DONE


KnowledgeFactory = Callable[[], Awaitable[KnowledgeSearchPort]]


class ClinicVoiceAgent:
    """High-level SDK facade over the compiled voice graph (S1)."""

    def __init__(  # noqa: PLR0913 - composition root wiring
        self,
        settings: Settings,
        *,
        services: ServiceBundle,
        chat_model: ChatModelPort,
        tool_executor: ToolExecutor,
        clock: Clock,
        traces: TraceRepository | None = None,
        knowledge: KnowledgeSearchPort | None = None,
        knowledge_factory: KnowledgeFactory | None = None,
        event_bus: EventBus | None = None,
        tools: Sequence[BaseTool] = (),
        close_resources: Callable[[], None] | None = None,
    ) -> None:
        self.settings = settings
        self._close_resources = close_resources
        self._services = services
        self._chat_model = chat_model
        self._tool_executor = tool_executor
        self._clock = clock
        self._traces = traces
        self._knowledge = knowledge
        self._knowledge_factory = knowledge_factory
        self._event_bus = event_bus
        self._tools = tuple(tools)
        self._summary = SummaryService(
            chat_model if settings.llm_provider != "fake" else None,
            timeout_s=settings.llm_timeout_s,
        )
        self._contexts: dict[str, _CallContext] = {}
        self._observers: dict[str, list[Callable[[CallEvent], None]]] = {}
        self._saver_cm: Any = None
        self._graph: CompiledStateGraph[Any, Any, Any, Any] | None = None

    # -- construction -----------------------------------------------------
    @classmethod
    def from_settings(cls, settings: Settings, ports: AgentPorts | None = None) -> ClinicVoiceAgent:
        """Build the agent from settings, wiring engine, services and model.

        The composition root lives at ``clinic_voice_agent.bootstrap`` because it
        must import adapters, which the application layer may not import. It is
        resolved dynamically so the hexagon stays one-directional and the module
        cycle (bootstrap imports the facade, the facade asks bootstrap to build)
        only exists at call time.
        """
        import importlib  # noqa: PLC0415 - only needed by this factory

        module = importlib.import_module("clinic_voice_agent.bootstrap")
        return cast(ClinicVoiceAgent, module.build_agent(settings, ports))

    async def __aenter__(self) -> ClinicVoiceAgent:
        await self.start()
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.aclose()

    async def start(self) -> None:
        """Open the checkpointer, build the graph and lazy-load knowledge."""
        if self._graph is not None:
            return
        if self._knowledge is None and self._knowledge_factory is not None:
            self._knowledge = await self._knowledge_factory()
            self._tool_executor = ToolExecutor(self._services, kb=self._knowledge)
        self._saver_cm = AsyncSqliteSaver.from_conn_string(str(self.settings.checkpoints_path))
        saver = await self._saver_cm.__aenter__()
        # ``from_conn_string`` accepts no serializer, so replace the default one
        # before the first checkpoint is read. The connection lifecycle stays
        # owned by the context manager.
        saver.serde = JsonPlusSerializer(allowed_msgpack_modules=CHECKPOINT_MSGPACK_TYPES)
        self._graph = build_graph(None, saver)

    async def aclose(self) -> None:
        """Close the checkpointer, release every per-call context and owned resources."""
        await self._close_saver()
        self._contexts.clear()
        if self._close_resources is not None:
            self._close_resources()

    async def _close_saver(self) -> None:
        if self._saver_cm is not None:
            await self._saver_cm.__aexit__(None, None, None)
            self._saver_cm = None
        self._graph = None

    # -- calls ------------------------------------------------------------
    def start_call(
        self,
        channel: str | ChannelKind = ChannelKind.TEXT,
        caller_label: str | None = None,
    ) -> CallHandle:
        """Create the call row and return its handle with the greeting."""
        return self.start_call_with_id(
            str(uuid.uuid4()), channel=channel, caller_label=caller_label
        )

    def start_call_with_id(
        self,
        call_id: str,
        *,
        channel: str | ChannelKind = ChannelKind.TEXT,
        caller_label: str | None = None,
    ) -> CallHandle:
        """Create a call row with a caller-supplied id (CLI ``--call-id``/evals)."""
        kind = channel if isinstance(channel, ChannelKind) else ChannelKind(str(channel))
        now = self._clock.now()
        call = self._services.calls.start(
            call_id=call_id,
            channel=kind.value,
            caller_label=caller_label,
            now=now,
        )
        greeting = es_ec.GREETING.format(
            greeting=part_of_day_greeting(now).capitalize(),
            clinic=CLINIC_NAME,
        )
        context = _CallContext(call_id=call_id, channel=kind.value, started_at=now)
        self._contexts[call_id] = context
        self._seed_filter(context)
        return CallHandle(
            call_id=call_id,
            greeting=greeting,
            channel=call.channel,
            started_at=call.started_at,
        )

    def observe(self, call_id: str, callback: Callable[[CallEvent], None]) -> Callable[[], None]:
        """Subscribe to this call's typed events; returns an unsubscribe callable."""
        listeners = self._observers.setdefault(call_id, [])
        listeners.append(callback)

        def unsubscribe() -> None:
            current = self._observers.get(call_id, [])
            if callback in current:
                current.remove(callback)
            if not current:
                self._observers.pop(call_id, None)

        return unsubscribe

    def attach(self, call_id: str) -> asyncio.Queue[AgentChunk]:
        """Return the per-call queue of follow-up sentences (approvals)."""
        return self._require_call(call_id).followups

    def detach(self, call_id: str) -> None:
        """Drop per-call observers and follow-up consumers."""
        self._observers.pop(call_id, None)

    def last_reply(self, call_id: str) -> AgentReply | None:
        """Return the last completed turn result (voice session bookkeeping)."""
        context = self._contexts.get(call_id)
        return None if context is None else context.last_reply

    def note_interrupted(self, call_id: str, spoken_prefix: str) -> None:
        """Tell the next graph turn that the caller interrupted the previous reply."""
        context = self._require_call(call_id)
        context.pending_interrupted = {"spoken_prefix": spoken_prefix}

    def note_recording(self, call_id: str, *, path: str | None, consent: bool | None) -> None:
        """Persist the recording state of a call (P3, relative file name only)."""
        changes: dict[str, Any] = {}
        if path is not None:
            changes["recording_path"] = path
        if consent is not None:
            changes["recording_consent"] = consent
        if changes:
            self._services.calls_repo.update(call_id, **changes)
        self.publish_event(
            "recording.state",
            call_id,
            {"active": path is not None, "consent": consent},
        )

    def publish_event(self, type: str, call_id: str, data: Mapping[str, Any]) -> None:
        """Emit a typed event to observers and the optional realtime bus."""
        event = CallEvent(type=type, call_id=call_id, data=dict(data), at=self._clock.now())
        for callback in tuple(self._observers.get(call_id, ())):
            callback(event)
        if self._event_bus is not None:
            self._event_bus.emit(type, call_id, event.data)

    def audit_event(self, event: str, *, call_id: str, payload: Mapping[str, Any]) -> None:
        """Append a voice-pipeline audit event (redaction happens in the log)."""
        self._services.audit.append(
            event=event, actor="voice-session", call_id=call_id, payload=dict(payload)
        )

    def record_turn_latency(self, call_id: str, latency: Mapping[str, int]) -> None:
        """Store the D12 latency fields on the last agent turn of the call."""
        agent_idx: int | None = None
        for turn in self._services.calls_repo.list_turns(call_id):
            if turn.role == "agent":
                agent_idx = turn.idx
        if agent_idx is None:
            return
        stored = {
            key: int(value)
            for key, value in latency.items()
            if key
            in {
                "endpoint_ms",
                "stt_ms",
                "llm_first_token_ms",
                "llm_total_ms",
                "tts_first_chunk_ms",
                "first_audio_ms",
            }
        }
        self._services.calls.update_turn_latency(call_id, idx=agent_idx, values=stored)

    async def respond(
        self,
        call_id: str,
        text: str,
        source: Source = "text",
        confidence: float | None = None,
    ) -> AgentReply:
        """Run one caller turn through the graph and return the reply."""
        context = self._require_call(call_id)
        await self.start()
        return await self._run_turn(context, TurnInput(text, source, confidence), sink=None)

    async def stream_respond(
        self,
        call_id: str,
        text: str,
        source: Source = "text",
        confidence: float | None = None,
    ) -> AsyncIterator[AgentChunk]:
        """Run one turn and yield its sentences as they are produced."""
        context = self._require_call(call_id)
        await self.start()
        queue: asyncio.Queue[Any] = asyncio.Queue()
        sink = _QueueSink(queue)

        async def run() -> None:
            try:
                await self._run_turn(context, TurnInput(text, source, confidence), sink=sink)
            finally:
                await sink.close()

        task = asyncio.create_task(run())
        try:
            while True:
                item = await queue.get()
                if item is sink.done_marker():
                    break
                yield item
        finally:
            if not task.done():
                task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    async def decide_approval(
        self,
        approval_id: str,
        approve: bool,
        reason: str | None = None,
        actor: str = "operator",
    ) -> ApprovalOutcome:
        """Persist an operator decision and resume the waiting graph."""
        record = self._services.approvals_repo.get(approval_id)
        if record is None:
            raise ApprovalNotFound(approval_id)
        if record.status != "pending":
            raise ApprovalError(f"approval is {record.status}")
        now = self._clock.now()
        if now >= record.expires_at:
            self._services.approvals_repo.mark_expired(approval_id, at=now)
            return await self._resume_approval(
                record.call_id,
                approval_id,
                "expired",
                actor="system",
                reason="approval_expired",
            )
        decision = "approved" if approve else "rejected"
        self._services.approvals.decide(
            approval_id,
            decision=decision,
            actor=actor,
            reason=reason,
            now=now,
        )
        call = self._services.calls_repo.get(record.call_id)
        if call is None or call.status != "active":
            self._services.approvals_repo.mark_unfulfilled(approval_id, at=now)
            self._services.handoff.create_ticket(
                call_id=record.call_id,
                reason="approval_unfulfilled",
                priority="normal",
                summary="Recepción debe llamar al paciente para confirmar la gestión.",
                now=now,
            )
            return ApprovalOutcome(
                approval_id=approval_id,
                status="unfulfilled_call_ended",
                spoken_text="",
                resumed=False,
            )
        return await self._resume_approval(
            record.call_id,
            approval_id,
            decision,
            actor=actor,
            reason=reason,
        )

    async def expire_approvals(self) -> int:
        """Expire overdue approvals, resuming live calls with the timeout path."""
        now = self._clock.now()
        due = [
            record
            for record in self._services.approvals_repo.list_pending()
            if record.expires_at <= now
        ]
        expired = self._services.approvals.expire_due(now=now)
        for record in due:
            if record.call_id in self._contexts:
                await self._resume_approval(
                    record.call_id,
                    record.id,
                    "expired",
                    actor="system",
                    reason="approval_expired",
                )
        return expired

    def respond_sync(
        self,
        call_id: str,
        text: str,
        source: Source = "text",
        confidence: float | None = None,
    ) -> AgentReply:
        """Synchronous wrapper for scripts; fails inside a running event loop."""

        async def run() -> AgentReply:
            await self.start()
            try:
                return await self.respond(call_id, text, source, confidence)
            finally:
                await self._close_saver()

        return _run_sync(run())

    def decide_approval_sync(
        self,
        approval_id: str,
        approve: bool,
        reason: str | None = None,
        actor: str = "operator",
    ) -> ApprovalOutcome:
        """Synchronous wrapper for scripts."""

        async def run() -> ApprovalOutcome:
            await self.start()
            try:
                return await self.decide_approval(approval_id, approve, reason, actor)
            finally:
                await self._close_saver()

        return _run_sync(run())

    def end_call_sync(self, call_id: str, reason: str = "hangup") -> CallSummary:
        """Synchronous wrapper for scripts."""

        async def run() -> CallSummary:
            await self.start()
            try:
                return await self.end_call(call_id, reason)
            finally:
                await self._close_saver()

        return _run_sync(run())

    async def run_call(  # noqa: PLR0913 - optional ports are test/CLI injection points
        self,
        telephony: Any,
        *,
        stt: Any = None,
        tts: Any = None,
        vad: Any = None,
        on_event: Callable[[CallEvent], None] | None = None,
        recorder: Any = None,
    ) -> Any:
        """Run a complete voice call over a telephony channel (S4, T13/T16)."""
        import importlib  # noqa: PLC0415 - avoids an adapters import at module load

        await self.start()
        if stt is None or tts is None or vad is None:
            bootstrap = importlib.import_module("clinic_voice_agent.bootstrap")
            components = bootstrap.build_voice_components(self.settings, stt=stt, tts=tts, vad=vad)
            stt = components.stt
            tts = components.tts
            vad = components.vad
        if recorder is None and self.settings.recording_enabled:
            recorder_module = importlib.import_module(
                "clinic_voice_agent.adapters.audio.wav_recorder"
            )
            recorder = recorder_module.WavRecorder(self.settings.recordings_dir, clock=self._clock)
        session_module = importlib.import_module("clinic_voice_agent.application.voice.session")
        deps = session_module.CallDependencies(
            agent=self,
            stt=stt,
            tts=tts,
            vad=vad,
            clock=self._clock,
            settings=self.settings,
            recorder=recorder,
        )
        session = session_module.CallSession(deps, telephony, on_event=on_event)
        return await session.run()

    async def expire_approval(self, approval_id: str) -> ApprovalOutcome:
        """Expire one approval and resume the waiting call through the timeout path."""
        record = self._services.approvals_repo.get(approval_id)
        if record is None:
            raise ApprovalNotFound(approval_id)
        now = self._clock.now()
        if record.status == "pending":
            self._services.approvals_repo.mark_expired(approval_id, at=now)
        if record.call_id not in self._contexts:
            return ApprovalOutcome(
                approval_id=approval_id,
                status="expired",
                spoken_text="",
                resumed=False,
            )
        return await self._resume_approval(
            record.call_id,
            approval_id,
            "expired",
            actor="system",
            reason="approval_expired",
        )

    async def end_call(self, call_id: str, reason: str = "hangup") -> CallSummary:
        """Persist the summary, close the call and release its context."""
        context = self._contexts.get(call_id)
        values = await self._snapshot_values(call_id) if self._graph is not None else {}
        identity = identity_from_dict(values.get("identity"))
        subject = identity.acting_for or identity.patient_id
        patient = (
            self._services.patients.get(subject)
            if subject is not None and identity.status is IdentityStatus.VERIFIED
            else None
        )
        appointments = (
            tuple(
                self._services.appointments.list_for_patient(patient.id, from_dt=self._clock.now())
            )
            if patient is not None
            else ()
        )
        tools = tuple(context.tools_used) if context is not None else _tools_from(values)
        output_filter = (
            context.filter_state.build(self._prompt_text()) if context is not None else None
        )
        summary = await self._summary.summarize(
            CallSummaryInput(
                intent=_last_caller_text(values),
                tools_used=tools,
                appointments=appointments,
                patient=patient,
                verified=patient is not None,
            ),
            now=self._clock.now(),
            output_filter=output_filter,
        )
        self._services.calls.attach_summary(call_id, summary)
        raw_handoff = values.get("handoff")
        handoff: dict[str, Any] = raw_handoff if isinstance(raw_handoff, dict) else {}
        ticket_id = str(handoff.get("ticket_id", "") or "") or None
        if handoff and not ticket_id:
            ticket = self._services.handoff.create_ticket(
                call_id=call_id,
                reason=str(handoff.get("reason", "handoff")),
                priority=str(handoff.get("priority", "normal")),
                summary=summary,
                now=self._clock.now(),
            )
            ticket_id = ticket.id
        ended = self._services.calls.end(call_id, reason=reason, now=self._clock.now())
        self._contexts.pop(call_id, None)
        return CallSummary(
            call_id=call_id,
            duration_ms=ended.duration_ms or 0,
            end_reason=reason,
            summary=summary,
            owner=ended.owner,
            ticket_id=ticket_id,
        )

    # -- internals --------------------------------------------------------
    def _require_call(self, call_id: str) -> _CallContext:
        context = self._contexts.get(call_id)
        if context is None:
            raise CallNotFound(call_id)
        return context

    def _seed_filter(self, context: _CallContext) -> None:
        values = context.filter_state
        values.add_allowed(
            CLINIC_PHONE,
            CLINIC_WHATSAPP,
            CLINIC_EMAIL,
            CLINIC_WEBSITE,
            EMERGENCY_PHONE,
        )
        values.add_forbidden(INTERNAL_ESCALATION_PHONE)
        for patient in self._services.patients.search("P", limit=200):
            values.add_forbidden(
                patient.full_name,
                patient.cedula,
                patient.phone,
                patient.email or None,
            )

    def _runtime(
        self,
        context: _CallContext,
        trace: TraceRecorder,
        events: _EventCollector,
        sink: ReplySink | None,
    ) -> CallRuntime:
        return CallRuntime(
            services=self._services,
            clock=self._clock,
            chat_model=self._chat_model,
            tool_executor=self._tool_executor,
            filter_factory=lambda: context.filter_state.build(self._prompt_text()),
            trace=trace,
            settings=self.settings,
            audit=self._services.audit,
            kb=self._knowledge,
            events=events,
            reply_sink=sink,
            tools=self._tools,
            model_cache=context.model_cache,
            filter_state=context.filter_state,
        )

    def _prompt_text(self) -> str:
        from clinic_voice_agent.application.graph.prompts import SYSTEM_PROMPT  # noqa: PLC0415

        return SYSTEM_PROMPT

    async def _snapshot_values(self, call_id: str) -> dict[str, Any]:
        if self._graph is None:
            return {}
        snapshot = await self._graph.aget_state(self._config(call_id))
        return dict(snapshot.values or {})

    def _config(self, call_id: str) -> RunnableConfig:
        return {"configurable": {"thread_id": call_id}}

    async def _turn_input(
        self,
        context: _CallContext,
        turn: TurnInput,
    ) -> dict[str, Any]:
        previous = await self._snapshot_values(context.call_id) if self._graph else {}
        interrupted = context.pending_interrupted
        context.pending_interrupted = None
        if not previous:
            state = dict(
                initial_state(
                    call_id=context.call_id,
                    channel=context.channel,
                    turn_text=turn.text,
                    source=turn.source,
                    turn_index=0,
                )
            )
            if interrupted is not None:
                state["interrupted"] = interrupted
            return state
        payload: dict[str, Any] = {
            "messages": [HumanMessage(content=turn.text)],
            "call_id": context.call_id,
            "turn_index": int(previous.get("turn_index", 0) or 0) + 1,
            "turn_source": turn.source,
            "turn_text": turn.text,
            "turn_confidence": turn.confidence,
            "ended": False,
        }
        if interrupted is not None:
            payload["interrupted"] = interrupted
        return payload

    async def _run_turn(
        self,
        context: _CallContext,
        turn: TurnInput,
        *,
        sink: ReplySink | None,
    ) -> AgentReply:
        if self._graph is None:
            raise RuntimeError("agent graph is not started")
        values, collector, interrupt_payload = await self._execute(
            context, await self._turn_input(context, turn), sink=sink
        )
        self._persist_turn(context, turn, values)
        self._remember_tools(context, values)
        self._update_call_row(context, values)
        reply = await self._reply_from_values(context, values, collector, interrupt_payload)
        context.last_reply = reply
        return reply

    async def _execute(
        self,
        context: _CallContext,
        graph_input: Any,
        *,
        sink: ReplySink | None,
    ) -> tuple[dict[str, Any], _EventCollector, Mapping[str, Any] | None]:
        if self._graph is None:
            raise RuntimeError("agent graph is not started")
        trace = TraceRecorder(context.call_id, model=self._chat_model.describe().model)
        collector = _EventCollector(
            context.call_id,
            self._clock,
            self._event_bus,
            observers=tuple(self._observers.get(context.call_id, ())),
        )
        runtime = self._runtime(context, trace, collector, sink)
        started_at = self._clock.now()
        started_ms = trace.now_ms()
        interrupt_payload: Mapping[str, Any] | None = None
        graph: Any = self._graph
        async for chunk in graph.astream(
            graph_input,
            self._config(context.call_id),
            context=runtime,
            stream_mode="updates",
        ):
            if isinstance(chunk, Mapping) and "__interrupt__" in chunk:
                interrupts = chunk["__interrupt__"]
                value = interrupts[0].value if isinstance(interrupts, Sequence) else None
                interrupt_payload = value if isinstance(value, Mapping) else {"value": value}
        values = await self._snapshot_values(context.call_id)
        self._persist_trace(context, trace, values, started_at, started_ms)
        return values, collector, interrupt_payload

    def _persist_trace(
        self,
        context: _CallContext,
        trace: TraceRecorder,
        values: Mapping[str, Any],
        started_at: datetime,
        started_ms: float,
    ) -> None:
        if self._traces is None:
            return
        snapshot = trace.snapshot()
        self._traces.add(
            TraceRecord(
                id=0,
                call_id=context.call_id,
                started_at=started_at,
                duration_ms=max(0, int(trace.now_ms() - started_ms)),
                spans=tuple(snapshot["spans"]),
                tokens_in=int(snapshot["tokens_in"]),
                tokens_out=int(snapshot["tokens_out"]),
                model=str(snapshot["model"]),
                turn_idx=int(values.get("turn_index", 0) or 0),
            )
        )

    def _persist_turn(
        self, context: _CallContext, turn: TurnInput, values: Mapping[str, Any]
    ) -> None:
        replies = self._agent_turn_text(values)
        self._services.calls.append_turn(
            call_id=context.call_id,
            idx=context.next_turn,
            role="caller",
            source=turn.source,
            text=turn.text,
            confidence=turn.confidence,
        )
        context.next_turn += 1
        if replies:
            self._services.calls.append_turn(
                call_id=context.call_id,
                idx=context.next_turn,
                role="agent",
                source="text",
                text=replies,
                decisions=build_turn_decisions(values, caller_text=turn.text),
            )
            context.next_turn += 1

    def _remember_tools(self, context: _CallContext, values: Mapping[str, Any]) -> None:
        for name in _tools_from(values):
            if name not in context.tools_used:
                context.tools_used.append(name)

    def _update_call_row(self, context: _CallContext, values: Mapping[str, Any]) -> None:
        identity = identity_from_dict(values.get("identity"))
        if identity.status is IdentityStatus.VERIFIED:
            subject = identity.acting_for or identity.patient_id
            if subject is not None:
                self._services.calls.mark_verified(context.call_id, patient_id=subject)
        self._services.calls.mark_progress(
            context.call_id,
            owner=str(values.get("owner", "bot")),
            risk_score=int(values.get("risk_score", 0) or 0),
        )

    def _agent_turn_text(self, values: Mapping[str, Any]) -> str:
        text = values.get("spoken_reply") or values.get("reply") or ""
        return str(text)

    async def _reply_from_values(
        self,
        context: _CallContext,
        values: dict[str, Any],
        collector: _EventCollector,
        interrupt_payload: Mapping[str, Any] | None,
    ) -> AgentReply:
        owner = str(values.get("owner", "bot"))
        identity = identity_from_dict(values.get("identity"))
        if identity.status.value != context.identity_status:
            context.identity_status = identity.status.value
            collector.emit(
                "identity.state",
                context.call_id,
                {
                    "status": identity.status.value,
                    "patient_id": identity.patient_id,
                    "acting_for": identity.acting_for,
                    "failed_attempts": identity.failed_attempts,
                    "attempts_left": max(0, 3 - identity.failed_attempts),
                },
            )
        collector.emit(
            "transcript.turn",
            context.call_id,
            {"role": "caller", "turn": context.next_turn},
        )
        if interrupt_payload is not None:
            approval = self._request_approval(context.call_id, interrupt_payload)
            collector.emit(
                "approval.requested",
                context.call_id,
                {
                    "approval_id": approval.id,
                    "tool": approval.tool,
                    "risk": approval.risk,
                    "rule_id": approval.rule_id,
                },
            )
            return AgentReply(
                text=es_ec.APPROVAL_HOLD,
                spoken_text=es_ec.APPROVAL_HOLD,
                events=tuple(collector.events),
                owner=owner,
                ended=False,
                pending_approval={
                    "approval_id": approval.id,
                    "tool": approval.tool,
                    "human_text": approval.human_text,
                    "risk": approval.risk,
                    "rule_id": approval.rule_id,
                    "expires_at": approval.expires_at.isoformat(),
                },
            )
        text = self._agent_turn_text(values)
        if text:
            collector.emit(
                "transcript.turn",
                context.call_id,
                {"role": "agent", "turn": context.next_turn, "text": redact(text)},
            )
        if not text and owner != "human":
            text = SAFE_FALLBACK
        first_token_ms, total_ms = _llm_latency(values)
        return AgentReply(
            text=text,
            spoken_text=text,
            events=tuple(collector.events),
            owner=owner,
            ended=bool(values.get("ended", False)),
            llm_first_token_ms=first_token_ms,
            llm_total_ms=total_ms,
        )

    def _request_approval(self, call_id: str, payload: Mapping[str, Any]) -> Any:
        tool = str(payload.get("tool", ""))
        args = {key: redact(str(value)) for key, value in dict(payload.get("args") or {}).items()}
        for pending in self._services.approvals_repo.list_pending():
            if (
                pending.call_id == call_id
                and pending.tool == tool
                and dict(pending.args_redacted) == args
            ):
                return pending
        return self._services.approvals.request(
            call_id=call_id,
            tool=tool,
            args=args,
            human_text=str(payload.get("human_text") or tool),
            risk=str(payload.get("risk") or "high"),
            rule_id=str(payload.get("rule_id") or "high_risk"),
            now=self._clock.now(),
        )

    async def _resume_approval(
        self,
        call_id: str,
        approval_id: str,
        decision: str,
        *,
        actor: str,
        reason: str | None,
    ) -> ApprovalOutcome:
        call = self._services.calls_repo.get(call_id)
        if call is None or call.status != "active" or self._graph is None:
            return ApprovalOutcome(
                approval_id=approval_id,
                status=decision,
                spoken_text="",
                resumed=False,
            )
        context = self._contexts.get(call_id)
        if context is None:
            return ApprovalOutcome(
                approval_id=approval_id,
                status=decision,
                spoken_text="",
                resumed=False,
            )
        snapshot = await self._graph.aget_state(self._config(call_id))
        has_interrupt = any(task.interrupts for task in snapshot.tasks)
        if not has_interrupt:
            return ApprovalOutcome(
                approval_id=approval_id,
                status=decision,
                spoken_text="",
                resumed=False,
            )
        values, _collector, _interrupt = await self._execute(
            context,
            Command(
                resume={
                    "decision": decision,
                    "actor": actor,
                    "reason": reason or "",
                }
            ),
            sink=None,
        )
        self._remember_tools(context, values)
        self._update_call_row(context, values)
        text = self._agent_turn_text(values)
        if text:
            self._services.calls.append_turn(
                call_id=context.call_id,
                idx=context.next_turn,
                role="agent",
                source="text",
                text=text,
                decisions=build_turn_decisions(values, caller_text=""),
            )
            context.next_turn += 1
            context.followups.put_nowait(AgentChunk(sentence=text, exempt=True, final=True))
        return ApprovalOutcome(
            approval_id=approval_id,
            status=decision,
            spoken_text=text,
            resumed=True,
            owner=str(values.get("owner", "bot")),
            handoff=bool(values.get("handoff")),
        )


def _llm_latency(values: Mapping[str, Any]) -> tuple[int | None, int | None]:
    """Read the agent node's timing from the checkpointed trace events."""
    first: int | None = None
    total: int | None = None
    for entry in values.get("trace_events", []) or []:
        if not isinstance(entry, Mapping):
            continue
        payload = entry.get("agent")
        if not isinstance(payload, Mapping):
            continue
        raw_first = payload.get("llm_first_token_ms")
        raw_total = payload.get("llm_total_ms")
        if raw_first is not None:
            first = int(float(raw_first))
        if raw_total is not None:
            total = int(float(raw_total))
    return first, total


def _run_sync[T](awaitable: Coroutine[Any, Any, T]) -> T:
    """Run one coroutine outside an event loop (script convenience)."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(awaitable)
    raise RuntimeError("sync wrappers cannot run inside an active event loop")


def _tools_from(values: Mapping[str, Any]) -> tuple[str, ...]:
    names: list[str] = []
    for message in values.get("messages", []) or []:
        if isinstance(message, ToolMessage) and message.name and message.name not in names:
            names.append(message.name)
    return tuple(names)


def _last_caller_text(values: Mapping[str, Any]) -> str | None:
    for message in reversed(values.get("messages", []) or []):
        if isinstance(message, HumanMessage):
            text = str(message.content).strip()
            return redact(text)[:200] or None
    return None


__all__ = [
    "AgentChunk",
    "AgentPorts",
    "AgentReply",
    "ApprovalOutcome",
    "CallEvent",
    "CallHandle",
    "CallNotFound",
    "CallSummary",
    "ClinicVoiceAgent",
    "TurnInput",
]
