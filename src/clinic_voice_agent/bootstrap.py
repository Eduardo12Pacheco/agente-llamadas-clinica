"""Partial composition root for T6: chat model, embedder and knowledge (S37/S39).

The rest of the bootstrap (services, graph, voice components) arrives in later
tasks; these builders are already the single place where settings turn into
concrete adapters.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy.engine import Engine

from clinic_voice_agent.adapters.audio.energy_vad import EnergyVad
from clinic_voice_agent.adapters.audio.fake_tts import FakeTts
from clinic_voice_agent.adapters.audio.faster_whisper_stt import FasterWhisperStt
from clinic_voice_agent.adapters.audio.model_store import ModelIntegrityError, ModelStore
from clinic_voice_agent.adapters.audio.piper_http_tts import PiperHttpTts
from clinic_voice_agent.adapters.audio.scripted_stt import ScriptedStt
from clinic_voice_agent.adapters.audio.silero_vad import SileroVad
from clinic_voice_agent.adapters.embeddings.fake import FakeEmbedder
from clinic_voice_agent.adapters.embeddings.ollama import OllamaEmbedder
from clinic_voice_agent.adapters.embeddings.openai import OpenAIEmbedder
from clinic_voice_agent.adapters.llm.fake import FakeChatModelPort, load_script
from clinic_voice_agent.adapters.llm.ollama import OllamaChatModelPort
from clinic_voice_agent.adapters.llm.openai import OpenAIChatModelPort
from clinic_voice_agent.adapters.persistence.audit import SqliteAuditLog
from clinic_voice_agent.adapters.persistence.db import make_engine, upgrade_to_head
from clinic_voice_agent.adapters.persistence.repositories import (
    AppointmentRepository,
    ApprovalRepository,
    AttemptRepository,
    CallRepository,
    EvalRunRepository,
    PatientRepository,
    TicketRepository,
    TraceRepository,
)
from clinic_voice_agent.adapters.persistence.secrets import FileSecretStore
from clinic_voice_agent.adapters.vectorstore.sqlite_vec_index import KnowledgeIndex
from clinic_voice_agent.application.agent import AgentPorts, ClinicVoiceAgent
from clinic_voice_agent.application.ports import (
    AuditLogPort,
    ChatModelPort,
    EmbeddingPort,
    KnowledgeSearchPort,
    SecretStore,
    SttPort,
    TtsPort,
    VadPort,
)
from clinic_voice_agent.application.rag.ingest import IngestSummary, ingest_kb
from clinic_voice_agent.application.rag.retriever import HybridKnowledgeSearch
from clinic_voice_agent.application.services import ServiceBundle
from clinic_voice_agent.application.services.approvals import ApprovalService
from clinic_voice_agent.application.services.booking import BookingService
from clinic_voice_agent.application.services.calls import CallService
from clinic_voice_agent.application.services.handoff import HandoffService
from clinic_voice_agent.application.services.identity import IdentityService
from clinic_voice_agent.application.services.patients import PatientService
from clinic_voice_agent.application.services.privacy import PrivacyService
from clinic_voice_agent.application.services.scheduling import SchedulingService
from clinic_voice_agent.application.tools.catalog import build_tools
from clinic_voice_agent.application.tools.impl import ToolExecutor
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.clock import DEMO_NOW, Clock, OffsetClock, SystemClock


@dataclass(frozen=True, slots=True)
class KnowledgeBundle:
    """The two physically separate indexes and their ingestion summary."""

    public: KnowledgeSearchPort
    internal: KnowledgeSearchPort
    public_index: KnowledgeIndex
    internal_index: KnowledgeIndex
    summary: IngestSummary

    @property
    def vec_enabled(self) -> bool:
        return self.summary.vec_enabled


def build_chat_model(
    settings: Settings, *, secret_store: SecretStore | None = None
) -> ChatModelPort:
    """Build the configured chat model adapter."""
    if settings.llm_provider == "fake":
        steps = load_script(settings.llm_script) if settings.llm_script is not None else []
        return FakeChatModelPort(steps, delay_s=settings.fake_llm_delay_s)
    if settings.llm_provider == "openai":
        if not settings.openai_model:
            raise ValueError("openai_model is required when llm_provider is openai")
        return OpenAIChatModelPort(
            model=settings.openai_model,
            secret_store=secret_store,
            timeout_s=settings.llm_timeout_s,
        )
    return OllamaChatModelPort(
        model=settings.llm_model,
        base_url=settings.ollama_url,
        temperature=settings.llm_temperature,
        num_ctx=settings.llm_num_ctx,
        timeout_s=settings.llm_timeout_s,
    )


def build_embedder(settings: Settings, *, secret_store: SecretStore | None = None) -> EmbeddingPort:
    """Build the configured embedding adapter."""
    if settings.embed_provider == "fake":
        return FakeEmbedder(dim=settings.embed_dim)
    if settings.embed_provider == "openai":
        return OpenAIEmbedder(
            model=settings.embed_model, dim=settings.embed_dim, secret_store=secret_store
        )
    return OllamaEmbedder(
        base_url=settings.ollama_url, model=settings.embed_model, dim=settings.embed_dim
    )


async def build_knowledge(
    settings: Settings,
    engine: Engine,
    *,
    embedder: EmbeddingPort | None = None,
    secret_store: SecretStore | None = None,
    ingest: bool = True,
) -> KnowledgeBundle:
    """Build both indexes and (incrementally) ingest the bundled knowledge base."""
    resolved = embedder or build_embedder(settings, secret_store=secret_store)
    public_index = KnowledgeIndex(
        "public", engine=engine, embedder=resolved, dim=settings.embed_dim
    )
    internal_index = KnowledgeIndex(
        "internal", engine=engine, embedder=resolved, dim=settings.embed_dim
    )
    public_index.ensure_schema()
    internal_index.ensure_schema()
    summary = (
        await ingest_kb([public_index, internal_index])
        if ingest
        else IngestSummary(documents=0, chunks=0, skipped=0, vec_enabled=public_index.vec_enabled)
    )
    return KnowledgeBundle(
        public=HybridKnowledgeSearch(public_index),
        internal=HybridKnowledgeSearch(internal_index),
        public_index=public_index,
        internal_index=internal_index,
        summary=summary,
    )


def build_stt(
    settings: Settings, *, store: ModelStore | None = None, model_factory: Any = None
) -> SttPort:
    """Build the configured speech-to-text adapter."""
    if settings.stt_provider == "fake":
        lines: list[str] = []
        if settings.stt_script is not None and settings.stt_script.is_file():
            lines = [
                line.strip()
                for line in settings.stt_script.read_text(encoding="utf-8").splitlines()
                if line.strip() and not line.lstrip().startswith("#")
            ]
        return ScriptedStt(lines, strict=False)
    resolved_store = store or ModelStore.bundled(settings.home)
    if model_factory is not None:
        return FasterWhisperStt(
            settings,
            resolved_store,
            model_factory=model_factory,
        )
    return FasterWhisperStt(settings, resolved_store)


def build_tts(settings: Settings) -> TtsPort:
    """Build the configured text-to-speech adapter (Piper over HTTP by default)."""
    if settings.tts_engine == "fake":
        return FakeTts()
    return PiperHttpTts(
        base_url=settings.tts_url,
        voice=settings.tts_voice,
        speaker_id=settings.tts_speaker_id,
        length_scale=settings.tts_length_scale,
    )


@dataclass(frozen=True, slots=True)
class VoiceComponents:
    """Speech adapters for one voice session (T13)."""

    stt: SttPort
    tts: TtsPort
    vad: VadPort


def build_voice_components(
    settings: Settings,
    *,
    stt: SttPort | None = None,
    tts: TtsPort | None = None,
    vad: VadPort | None = None,
) -> VoiceComponents:
    """Build (or reuse) the STT, TTS and VAD adapters for a call."""
    return VoiceComponents(
        stt=stt or build_stt(settings),
        tts=tts or build_tts(settings),
        vad=vad or build_vad(settings),
    )


def build_vad(settings: Settings, *, model_path: Path | None = None) -> VadPort:
    """Build Silero VAD, falling back to the energy VAD when it cannot load."""
    del settings
    path = model_path or resource_kb_root() / "models" / "silero_vad.onnx"
    try:
        return SileroVad(path)
    except (ModelIntegrityError, OSError, RuntimeError):
        return EnergyVad()


def _identity_salt(settings: Settings, secret_store: SecretStore | None) -> str:
    if settings.identity_salt is not None:
        return settings.identity_salt.get_secret_value()
    store = secret_store or FileSecretStore(settings.secrets_path)
    existing = store.get("identity_salt")
    if existing:
        return existing
    generated = secrets.token_hex(16)
    store.set("identity_salt", generated)
    return generated


def build_services(
    engine: Engine,
    clock: Clock,
    settings: Settings,
    *,
    audit: AuditLogPort | None = None,
    secret_store: SecretStore | None = None,
) -> ServiceBundle:
    """Wire repositories and application services around one SQLite engine."""
    resolved_audit = audit or SqliteAuditLog(engine, clock=clock)
    patients = PatientRepository(engine)
    appointments = AppointmentRepository(engine)
    tickets = TicketRepository(engine)
    approvals = ApprovalRepository(engine)
    calls = CallRepository(engine)
    attempts = AttemptRepository(engine)
    identity = IdentityService(
        patients,
        attempts,
        resolved_audit,
        salt=_identity_salt(settings, secret_store),
        allow_synthetic=settings.synthetic_data,
    )
    return ServiceBundle(
        patients=patients,
        appointments=appointments,
        tickets=tickets,
        approvals_repo=approvals,
        calls_repo=calls,
        traces=TraceRepository(engine),
        eval_runs=EvalRunRepository(engine),
        attempts=attempts,
        audit=resolved_audit,
        clock=clock,
        identity=identity,
        scheduling=SchedulingService(appointments, clock),
        booking=BookingService(patients, appointments, resolved_audit, clock),
        registration=PatientService(
            patients, resolved_audit, clock, allow_synthetic=settings.synthetic_data
        ),
        handoff=HandoffService(tickets, resolved_audit, clock),
        approvals=ApprovalService(approvals, resolved_audit, clock),
        calls=CallService(calls, resolved_audit, clock),
        privacy=PrivacyService(
            patients,
            resolved_audit,
            clock,
            calls=calls,
            recordings_dir=settings.recordings_dir,
        ),
        allow_synthetic=settings.synthetic_data,
    )


def build_agent(settings: Settings, ports: AgentPorts | None = None) -> ClinicVoiceAgent:
    """Build the SDK facade with the configured adapters and services (T9)."""
    resolved = ports or AgentPorts()
    _ = settings.data_dir
    engine = make_engine(settings.data_dir)
    upgrade_to_head(settings.data_dir)
    clock: Clock
    if resolved.clock is not None:
        clock = resolved.clock
    elif settings.demo:
        clock = OffsetClock(DEMO_NOW)
    else:
        clock = SystemClock()
    secret_store = FileSecretStore(settings.secrets_path)
    services = resolved.services or build_services(
        engine, clock, settings, secret_store=secret_store
    )
    chat_model = resolved.chat_model or build_chat_model(settings, secret_store=secret_store)
    embedder = build_embedder(settings, secret_store=secret_store)
    knowledge = resolved.knowledge

    async def knowledge_factory() -> KnowledgeSearchPort:
        bundle = await build_knowledge(
            settings,
            engine,
            embedder=embedder,
            secret_store=secret_store,
            ingest=True,
        )
        return bundle.public

    return ClinicVoiceAgent(
        settings,
        services=services,
        chat_model=chat_model,
        tool_executor=ToolExecutor(services, kb=knowledge),
        clock=clock,
        traces=resolved.traces or TraceRepository(engine),
        knowledge=knowledge,
        knowledge_factory=None if knowledge is not None else knowledge_factory,
        event_bus=resolved.event_bus,
        tools=build_tools(),
        close_resources=engine.dispose,
    )


def resource_kb_root() -> Path:
    """Filesystem location of the bundled knowledge base (source checkouts)."""
    from importlib.resources import files  # noqa: PLC0415 - cheap, avoids import cost

    return Path(str(files("clinic_voice_agent") / "resources"))


__all__ = [
    "KnowledgeBundle",
    "VoiceComponents",
    "build_agent",
    "build_chat_model",
    "build_embedder",
    "build_knowledge",
    "build_services",
    "build_stt",
    "build_tts",
    "build_vad",
    "build_voice_components",
    "resource_kb_root",
]
