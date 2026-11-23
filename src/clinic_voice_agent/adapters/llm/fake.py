"""Deterministic scripted chat model used by tests, CI and the offline demo (D5).

``ScriptedChatModel`` is a real ``BaseChatModel`` so the graph, ``bind_tools``
and streaming code paths are exercised exactly as they are with Ollama. Scripts
are YAML lists of ``{"text": ...}`` and/or ``{"tool_calls": [...]}`` steps.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator, Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml
from langchain_core.callbacks import AsyncCallbackManagerForLLMRun, CallbackManagerForLLMRun
from langchain_core.language_models import LanguageModelInput
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from pydantic import Field

from clinic_voice_agent.domain.models import ModelInfo, ModelStatus

_TEMPLATE = re.compile(r"^\$(slot|appt)\[(\d+)\]$")
_SLOT_FIELD_TEMPLATE = re.compile(r"^\$slot_(id|start|branch|practitioner)\[(\d+)\]$")
_SLOT_FIELDS = {
    "id": "slot_id",
    "start": "start_at",
    "branch": "branch",
    "practitioner": "practitioner_id",
}
_SCRIPT_KEYS = ("steps", "llm", "turns")


class ScriptExhausted(RuntimeError):
    """Raised when a strict script runs out of steps (a test failure)."""


def _resolve_args(args: Mapping[str, Any], messages: Sequence[BaseMessage]) -> dict[str, Any]:
    """Resolve ``$slot[n]`` / ``$appt[n]`` placeholders from the latest tool result."""
    return {key: _resolve_value(value, messages) for key, value in args.items()}


def _resolve_value(  # noqa: PLR0911 - one branch per placeholder shape
    value: Any, messages: Sequence[BaseMessage]
) -> Any:
    if isinstance(value, Mapping):
        return {key: _resolve_value(item, messages) for key, item in value.items()}
    if isinstance(value, list):
        return [_resolve_value(item, messages) for item in value]
    if not isinstance(value, str):
        return value
    match = _TEMPLATE.match(value)
    if match is None:
        field_match = _SLOT_FIELD_TEMPLATE.match(value)
        if field_match is not None:
            return _slot_field(messages, field_match.group(1), int(field_match.group(2)))
        return value
    kind, raw_index = match.groups()
    index = int(raw_index)
    values = _slot_ids(messages) if kind == "slot" else _appointment_ids(messages)
    if index >= len(values):
        return value
    return values[index]


def _slot_field(messages: Sequence[BaseMessage], field: str, index: int) -> Any:
    payload = _latest_tool_payload(messages, "find_available_slots")
    if payload is None:
        return f"$slot_{field}[{index}]"
    raw = payload.get("slots", [])
    if not isinstance(raw, list) or index >= len(raw):
        return f"$slot_{field}[{index}]"
    item = raw[index]
    if not isinstance(item, Mapping):
        return f"$slot_{field}[{index}]"
    return item.get(_SLOT_FIELDS[field], f"$slot_{field}[{index}]")


def _latest_tool_payload(messages: Sequence[BaseMessage], name: str) -> Mapping[str, Any] | None:
    for message in reversed(messages):
        if isinstance(message, ToolMessage) and getattr(message, "name", None) == name:
            try:
                payload = json.loads(str(message.content))
            except (TypeError, ValueError):
                return None
            return payload if isinstance(payload, Mapping) else None
    return None


def _slot_ids(messages: Sequence[BaseMessage]) -> list[str]:
    payload = _latest_tool_payload(messages, "find_available_slots")
    if payload is None:
        return []
    raw = payload.get("slots", [])
    if not isinstance(raw, list):
        return []
    result: list[str] = []
    for item in raw:
        if isinstance(item, Mapping) and "slot_id" in item:
            result.append(str(item["slot_id"]))
        elif isinstance(item, str):
            result.append(item)
    return result


def _appointment_ids(messages: Sequence[BaseMessage]) -> list[str]:
    payload = _latest_tool_payload(messages, "get_my_appointments")
    if payload is None:
        return []
    raw = payload.get("appointments", [])
    if not isinstance(raw, list):
        return []
    result: list[str] = []
    for item in raw:
        if isinstance(item, Mapping):
            identifier = item.get("id", item.get("appointment_id"))
            if identifier is not None:
                result.append(str(identifier))
        elif isinstance(item, str):
            result.append(item)
    return result


def _usage(messages: Sequence[BaseMessage], text: str) -> dict[str, int]:
    input_tokens = max(1, sum(len(str(message.content).split()) for message in messages))
    output_tokens = len(text.split())
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens,
    }


class ScriptedChatModel(BaseChatModel):
    """A chat model that replays a finite list of scripted steps."""

    steps: list[dict[str, Any]] = Field(default_factory=list)
    cursor: int = 0
    strict: bool = True
    delay_s: float = 0.0

    @property
    def _llm_type(self) -> str:
        return "scripted-fake"

    def bind_tools(
        self,
        tools: Sequence[dict[str, Any] | type | Any | BaseTool],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> Runnable[LanguageModelInput, AIMessage]:
        """The script decides which tool to call; the catalogue is ignored."""
        return self

    def _next_message(self, messages: Sequence[BaseMessage]) -> AIMessage:
        if self.cursor >= len(self.steps):
            if self.strict:
                raise ScriptExhausted(f"scripted model exhausted after {len(self.steps)} step(s)")
            return AIMessage(content="")
        index = self.cursor
        step = self.steps[index]
        self.cursor += 1
        text = str(step.get("text", ""))
        tool_calls = [
            {
                "name": str(call["name"]),
                "args": _resolve_args(call.get("args", {}), messages),
                "id": str(call.get("id", f"call_{index}_{position}")),
                "type": "tool_call",
            }
            for position, call in enumerate(step.get("tool_calls", []))
        ]
        return AIMessage(
            content=text,
            tool_calls=tool_calls,
            usage_metadata=_usage(messages, text),
        )

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        message = self._next_message(messages)
        return ChatResult(generations=[ChatGeneration(message=message)])

    async def _astream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        message = self._next_message(messages)
        words = str(message.content).split(" ")
        for position, word in enumerate(words):
            if self.delay_s:
                await asyncio.sleep(self.delay_s)
            suffix = " " if position < len(words) - 1 else ""
            yield ChatGenerationChunk(message=AIMessageChunk(content=word + suffix))
        for position, call in enumerate(message.tool_calls):
            yield ChatGenerationChunk(
                message=AIMessageChunk(
                    content="",
                    tool_call_chunks=[
                        {
                            "name": call["name"],
                            "args": json.dumps(call["args"], ensure_ascii=False),
                            "id": call["id"],
                            "index": position,
                        }
                    ],
                )
            )
        yield ChatGenerationChunk(
            message=AIMessageChunk(
                content="",
                usage_metadata=message.usage_metadata,
            )
        )


def load_script(path: Path) -> list[dict[str, Any]]:
    """Load a YAML script as a flat list of steps.

    Accepted top-level shapes: a list of steps, a mapping with ``steps``,
    ``llm`` or ``turns``, and a ``turns`` list of per-turn step lists (flattened).
    """
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if raw is None:
        return []
    if isinstance(raw, Mapping):
        for key in _SCRIPT_KEYS:
            if key in raw:
                raw = raw[key]
                break
        else:
            raise ValueError(
                "script must be a steps list or a mapping with 'steps', 'llm' or 'turns'"
            )
    if not isinstance(raw, list):
        raise ValueError("script must contain a steps list")
    steps: list[dict[str, Any]] = []
    for item in raw:
        if isinstance(item, list):
            steps.extend(_validate_step(step) for step in item)
        else:
            steps.append(_validate_step(item))
    return steps


def _validate_step(step: Any) -> dict[str, Any]:
    if not isinstance(step, Mapping):
        raise ValueError("each script step must be a mapping")
    if "text" not in step and "tool_calls" not in step:
        raise ValueError("each script step needs 'text' or 'tool_calls'")
    return dict(step)


class FakeChatModelPort:
    """``ChatModelPort`` implementation backed by :class:`ScriptedChatModel`."""

    def __init__(
        self,
        steps: Sequence[Mapping[str, Any]],
        *,
        delay_s: float = 0.0,
        strict: bool = True,
    ) -> None:
        self._steps = [dict(step) for step in steps]
        self._delay_s = delay_s
        self._strict = strict

    def build(self, tools: Sequence[BaseTool]) -> Runnable[LanguageModelInput, AIMessage]:
        return ScriptedChatModel(
            steps=[dict(step) for step in self._steps],
            delay_s=self._delay_s,
            strict=self._strict,
        )

    def describe(self) -> ModelInfo:
        return ModelInfo(provider="fake", model="scripted-fake")

    async def healthcheck(self) -> ModelStatus:
        return ModelStatus(ok=True, detail="scripted fake model ready", latency_ms=0.0)


__all__ = [
    "FakeChatModelPort",
    "ScriptExhausted",
    "ScriptedChatModel",
    "load_script",
]
