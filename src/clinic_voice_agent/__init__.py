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
]
