"""LLM agent node with sentence-level streaming through the output filter (T8)."""

from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage, AIMessageChunk
from langgraph.runtime import Runtime

from clinic_voice_agent.application.graph.context import CallRuntime, require_context
from clinic_voice_agent.application.graph.prompts import build_messages
from clinic_voice_agent.application.graph.routing import MAX_AGENT_ITERATIONS
from clinic_voice_agent.application.graph.state import VoiceState
from clinic_voice_agent.application.trace import traced
from clinic_voice_agent.domain.policy.output_filter import (
    SAFE_FALLBACK,
    StreamingOutputFilter,
)
from clinic_voice_agent.domain.speech.formatter import SpeechFormatter
from clinic_voice_agent.domain.speech.segmenter import SentenceSegmenter
from clinic_voice_agent.locale import es_ec


async def _stream_sentence(
    text: str,
    *,
    ctx: CallRuntime,
    stream_filter: StreamingOutputFilter,
    formatter: SpeechFormatter,
    state: VoiceState,
) -> tuple[bool, str | None, int]:
    """Filter + format one sentence; return (blocked, rule, words emitted)."""
    result = stream_filter.check(text)
    if result.blocked:
        ctx.audit.append(
            event="policy.blocked_output",
            actor="agent",
            call_id=state.get("call_id"),
            payload={"rule": result.rule or "unknown", "matches": list(result.matches)},
        )
        if ctx.reply_sink is not None:
            await ctx.reply_sink.emit_blocked(result.rule or "blocked")
        return True, result.rule, 0
    formatted = formatter.format(text)
    if formatted.text and ctx.reply_sink is not None:
        await ctx.reply_sink.emit_sentence(formatted.text, exempt=False, final=False)
    return False, None, len(formatted.text.split())


@traced("agent")
async def agent_node(state: VoiceState, runtime: Runtime[CallRuntime]) -> dict[str, Any]:
    """Call the chat model, stream its sentences and remember the AIMessage."""
    ctx = require_context(runtime)
    iterations = int(state.get("agent_iterations", 0) or 0)
    if iterations >= MAX_AGENT_ITERATIONS:
        return {
            "reply_override": es_ec.GRAPH_BUDGET_FALLBACK,
            "reply_exempt": False,
            "trace_events": [{"agent": {"budget_exhausted": True}}],
        }

    messages = build_messages(state)
    model = _bound_model(ctx)
    segmenter = SentenceSegmenter()
    stream_filter = StreamingOutputFilter(ctx.filter_factory())
    formatter = SpeechFormatter(ctx.clock)
    started = ctx.trace.now_ms()
    first_token_ms: float | None = None
    raw_parts: list[str] = []
    accumulated: AIMessageChunk | None = None
    emitted = False
    risk = int(state.get("risk_score", 0) or 0)

    async for chunk in model.astream(messages):
        if not isinstance(chunk, AIMessageChunk):
            continue
        accumulated = chunk if accumulated is None else accumulated + chunk
        content = chunk.content
        if not isinstance(content, str) or not content:
            continue
        if first_token_ms is None:
            first_token_ms = ctx.trace.now_ms() - started
        raw_parts.append(content)
        for sentence in segmenter.push(content):
            blocked, _rule, words = await _stream_sentence(
                sentence,
                ctx=ctx,
                stream_filter=stream_filter,
                formatter=formatter,
                state=state,
            )
            if blocked:
                risk += 5
                return {
                    "messages": [_final_message(accumulated, raw_parts)],
                    "agent_iterations": iterations + 1,
                    "reply": "",
                    "reply_override": SAFE_FALLBACK,
                    "reply_exempt": True,
                    "streamed": emitted,
                    "risk_score": risk,
                    "trace_events": [
                        {
                            "agent": {
                                "blocked_output": True,
                                "llm_first_token_ms": first_token_ms,
                                "tokens_out": 0,
                            }
                        }
                    ],
                }
            emitted = emitted or words > 0

    for sentence in segmenter.flush():
        blocked, _rule, words = await _stream_sentence(
            sentence,
            ctx=ctx,
            stream_filter=stream_filter,
            formatter=formatter,
            state=state,
        )
        if blocked:
            risk += 5
            return {
                "messages": [_final_message(accumulated, raw_parts)],
                "agent_iterations": iterations + 1,
                "reply": "",
                "reply_override": SAFE_FALLBACK,
                "reply_exempt": True,
                "streamed": emitted,
                "risk_score": risk,
                "trace_events": [{"agent": {"blocked_output": True}}],
            }
        emitted = emitted or words > 0

    message = _final_message(accumulated, raw_parts)
    total_ms = ctx.trace.now_ms() - started
    usage: dict[str, Any] = dict(message.usage_metadata or {})
    ctx.trace.add_tokens(
        input_tokens=int(usage.get("input_tokens", 0)),
        output_tokens=int(usage.get("output_tokens", 0)),
    )
    return {
        "messages": [message],
        "agent_iterations": iterations + 1,
        "reply": str(message.content),
        "reply_override": None,
        "reply_exempt": False,
        "streamed": emitted,
        "trace_events": [
            {
                "agent": {
                    "llm_first_token_ms": round(first_token_ms, 3)
                    if first_token_ms is not None
                    else None,
                    "llm_total_ms": round(total_ms, 3),
                    "tokens_in": int(usage.get("input_tokens", 0)),
                    "tokens_out": int(usage.get("output_tokens", 0)),
                }
            }
        ],
    }


def _bound_model(ctx: CallRuntime) -> Any:
    if ctx.model_cache:
        return ctx.model_cache[0]
    model = ctx.chat_model.build(ctx.tools)
    ctx.model_cache.append(model)
    return model


def _final_message(accumulated: AIMessageChunk | None, raw_parts: list[str]) -> AIMessage:
    if accumulated is None:
        return AIMessage(content="".join(raw_parts))
    return AIMessage(
        content=str(accumulated.content) if accumulated.content else "".join(raw_parts),
        tool_calls=list(accumulated.tool_calls),
        usage_metadata=accumulated.usage_metadata,
    )


__all__ = ["agent_node"]
