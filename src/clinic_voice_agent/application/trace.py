"""Per-run trace recorder for graph spans (S38, T8).

The recorder is cheap and synchronous; the facade persists its snapshot through
``TraceRepository`` after redacting it (T9). Every node is wrapped with
:func:`traced`, which records duration, success and arbitrary metadata.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import wraps
from typing import Any, TypeVar

from clinic_voice_agent.domain.policy.redaction import redact


@dataclass(frozen=True, slots=True)
class TraceSpan:
    """One timed span inside a graph run."""

    name: str
    start_ms: float
    end_ms: float
    ok: bool = True
    data: Mapping[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "start_ms": round(self.start_ms, 3),
            "end_ms": round(self.end_ms, 3),
            "duration_ms": round(max(0.0, self.end_ms - self.start_ms), 3),
            "ok": self.ok,
            "data": dict(self.data),
        }


class TraceRecorder:
    """Collect spans and token counts for one graph run."""

    def __init__(self, call_id: str, *, model: str = "scripted-fake") -> None:
        self._call_id = call_id
        self._model = model
        self._started_ms = self.now_ms()
        self._spans: list[TraceSpan] = []
        self._tokens_in = 0
        self._tokens_out = 0

    @staticmethod
    def now_ms() -> float:
        """Monotonic milliseconds; safe to use for durations."""
        return time.monotonic() * 1000.0

    def add_span(
        self,
        name: str,
        *,
        start_ms: float,
        end_ms: float,
        ok: bool = True,
        data: Mapping[str, Any] | None = None,
    ) -> TraceSpan:
        """Append a completed span, redacting its metadata."""
        redacted = {str(key): redact(str(value)) for key, value in (data or {}).items()}
        span = TraceSpan(name=name, start_ms=start_ms, end_ms=end_ms, ok=ok, data=redacted)
        self._spans.append(span)
        return span

    @contextmanager
    def span(self, name: str, **data: Any) -> Iterator[TraceSpan | None]:
        """Time a block; failures are recorded and re-raised."""
        started = self.now_ms()
        try:
            yield None
        except Exception:
            self.add_span(name, start_ms=started, end_ms=self.now_ms(), ok=False, data=data)
            raise
        else:
            self.add_span(name, start_ms=started, end_ms=self.now_ms(), ok=True, data=data)

    def add_tokens(self, *, input_tokens: int = 0, output_tokens: int = 0) -> None:
        """Accumulate token usage reported by the chat model."""
        self._tokens_in += max(0, input_tokens)
        self._tokens_out += max(0, output_tokens)

    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-serialisable snapshot of the run."""
        return {
            "call_id": self._call_id,
            "model": self._model,
            "started_ms": round(self._started_ms, 3),
            "spans": [span.as_dict() for span in self._spans],
            "tokens_in": self._tokens_in,
            "tokens_out": self._tokens_out,
        }


_StateT = TypeVar("_StateT")
_RuntimeT = TypeVar("_RuntimeT")
_ResultT = TypeVar("_ResultT")


def traced(
    name: str,
) -> Callable[
    [Callable[[_StateT, _RuntimeT], Awaitable[_ResultT]]],
    Callable[[_StateT, _RuntimeT], Awaitable[_ResultT]],
]:
    """Record one span per node invocation, using the runtime's recorder."""

    def decorator(
        function: Callable[[_StateT, _RuntimeT], Awaitable[_ResultT]],
    ) -> Callable[[_StateT, _RuntimeT], Awaitable[_ResultT]]:
        @wraps(function)
        async def wrapper(state: _StateT, runtime: _RuntimeT) -> _ResultT:
            context = getattr(runtime, "context", None)
            recorder = getattr(context, "trace", None)
            if not isinstance(recorder, TraceRecorder):
                return await function(state, runtime)
            started = recorder.now_ms()
            try:
                result = await function(state, runtime)
            except Exception:
                recorder.add_span(name, start_ms=started, end_ms=recorder.now_ms(), ok=False)
                raise
            recorder.add_span(name, start_ms=started, end_ms=recorder.now_ms(), ok=True)
            return result

        return wrapper

    return decorator


__all__ = ["TraceRecorder", "TraceSpan", "traced"]
