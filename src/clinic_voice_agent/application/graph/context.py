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
from clinic_voice_agent.domain.models import PatientRecord
from clinic_voice_agent.domain.policy.output_filter import (
    AllowedValues,
    ForbiddenValues,
    OutputFilter,
)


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


@dataclass(slots=True)
class FilterValues:
    """Live allow/deny literals for the output filter (S8, T9).

    The identity and read-back nodes add the caller's own values as they are
    collected, so the filter can allow a legitimate read-back while still
    blocking every other patient's data.
    """

    allowed: set[str] = field(default_factory=set)
    forbidden: set[str] = field(default_factory=set)

    def add_allowed(self, *values: str | None) -> None:
        """Allow literals the current caller may legitimately hear."""
        for value in values:
            if value:
                text = str(value).strip()
                if text:
                    self.allowed.add(text)
                    self.forbidden.discard(text)

    def allow_owner(self, patient: PatientRecord) -> None:
        """Allow the verified owner's own P1 values and stop blocking them."""
        self.add_allowed(
            patient.full_name,
            patient.cedula,
            patient.phone,
            patient.email or None,
        )

    def add_forbidden(self, *values: str | None) -> None:
        """Block literals that must never reach a patient-facing reply."""
        for value in values:
            if value:
                text = str(value).strip()
                if text:
                    self.forbidden.add(text)

    def build(self, prompt_text: str) -> OutputFilter:
        """Build an output filter reflecting the current literals."""
        return OutputFilter(
            AllowedValues(frozenset(self.allowed)),
            ForbiddenValues(frozenset(self.forbidden)),
            prompt_text,
        )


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
    filter_state: FilterValues | None = None


def require_context(runtime: object) -> CallRuntime:
    """Return the live context or fail loudly (never silently degrade)."""
    context = getattr(runtime, "context", None)
    if not isinstance(context, CallRuntime):
        raise GraphRuntimeError("the graph needs a CallRuntime passed through context=<runtime>")
    return context


__all__ = [
    "CallRuntime",
    "FilterFactory",
    "FilterValues",
    "GraphRuntimeError",
    "ReplySink",
    "RuntimeFactory",
    "require_context",
]
