"""Receptionist voice agent for the fictional Clinica Dental Ceibo.

Public SDK surface (S1): the facade, its typed inputs/outputs, the settings
model and the pluggable channel/LLM ports.
"""

from importlib.metadata import version

from clinic_voice_agent.application.agent import (
    AgentChunk,
    AgentPorts,
    AgentReply,
    ApprovalOutcome,
    CallEvent,
    CallHandle,
    CallNotFound,
    CallSummary,
    ClinicVoiceAgent,
    TurnInput,
)
from clinic_voice_agent.application.ports import (
    ChatModelPort,
    EmbeddingPort,
    EventBus,
    KnowledgeSearchPort,
    SttPort,
    TelephonyPort,
    TtsPort,
    VadPort,
)
from clinic_voice_agent.config import Settings

__version__ = version("agente-llamadas-clinica")


def seed_demo_data(settings: Settings, *, reset: bool = False) -> None:
    """Seed the deterministic synthetic clinic dataset into ``settings.home``.

    This is the public convenience entry point used by the SDK examples: it
    applies the migrations and loads the same 60-patient demo dataset as
    ``clinic-voice seed``. It is idempotent unless ``reset`` is true.
    """
    from clinic_voice_agent.adapters.persistence.db import (  # noqa: PLC0415
        make_engine,
        upgrade_to_head,
    )
    from clinic_voice_agent.adapters.persistence.seed import seed_demo  # noqa: PLC0415
    from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock  # noqa: PLC0415

    upgrade_to_head(settings.data_dir)
    seed_demo(make_engine(settings.data_dir), FakeClock(DEMO_NOW), reset=reset)


__all__ = [
    "AgentChunk",
    "AgentPorts",
    "AgentReply",
    "ApprovalOutcome",
    "CallEvent",
    "CallHandle",
    "CallNotFound",
    "CallSummary",
    "ChatModelPort",
    "ClinicVoiceAgent",
    "EmbeddingPort",
    "EventBus",
    "KnowledgeSearchPort",
    "Settings",
    "SttPort",
    "TelephonyPort",
    "TtsPort",
    "TurnInput",
    "VadPort",
    "__version__",
    "seed_demo_data",
]
