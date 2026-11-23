"""Graph runtime context and reply sink (D4, T8).

``CallRuntime`` travels through LangGraph's ``context=`` parameter and is never
checkpointed, so it may hold services, clocks, sinks and other live objects.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from langchain_core.tools import BaseTool

from clinic_voice_agent.application.ports import (
    AuditLogPort,
    ChatModelPort,
    EventBus,
    KnowledgeSearchPort,
)
from clinic_voice_agent.application.services import ServiceBundle
from clinic_voice_agent.application.tools.impl import ToolExecutor
from clinic_voice_agent.application.trace import TraceRecorder
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.clock import Clock
from clinic_voice_agent.domain.policy.output_filter import OutputFilter


class ReplySink(Protocol):
    """Destination of streamed agent sentences (voice channel, CLI or tests)."""

    async def emit_sentence(
        self, text: str, *, exempt: bool = False, final: bool = False
    ) -> None: ...

    async def emit_blocked(self, reason: str) -> None: ...


FilterFactory = Callable[[], OutputFilter]
RuntimeFactory = Callable[[], "CallRuntime"]


class GraphRuntimeError(RuntimeError):
    """The graph was invoked without a usable runtime context."""


@dataclass(frozen=True, slots=True)
class CallRuntime:
    """Live dependencies of one call (never checkpointed)."""

    services: ServiceBundle
    clock: Clock
    chat_model: ChatModelPort
    tool_executor: ToolExecutor
    filter_factory: FilterFactory
    trace: TraceRecorder
    settings: Settings
    audit: AuditLogPort
    kb: KnowledgeSearchPort | None = None
    events: EventBus | None = None
    reply_sink: ReplySink | None = None
    tools: Sequence[BaseTool] = ()
    # Built once per call: scripted models are stateful, so rebuilding the
    # runnable on every agent iteration would replay the same script step.
    model_cache: list[Any] = field(default_factory=list)


def require_context(runtime: object) -> CallRuntime:
    """Return the live context or fail loudly (never silently degrade)."""
    context = getattr(runtime, "context", None)
    if not isinstance(context, CallRuntime):
        raise GraphRuntimeError("the graph needs a CallRuntime passed through context=<runtime>")
    return context


__all__ = [
    "CallRuntime",
    "FilterFactory",
    "GraphRuntimeError",
    "ReplySink",
    "RuntimeFactory",
    "require_context",
]
