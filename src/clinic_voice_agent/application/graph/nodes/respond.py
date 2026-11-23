"""Respond node: final output filter, voice formatter and reply history (T8)."""

from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage
from langgraph.runtime import Runtime

from clinic_voice_agent.application.graph.context import CallRuntime, require_context
from clinic_voice_agent.application.graph.state import VoiceState
from clinic_voice_agent.application.trace import traced
from clinic_voice_agent.domain.policy.output_filter import SAFE_FALLBACK
from clinic_voice_agent.domain.speech.confirm import is_goodbye
from clinic_voice_agent.domain.speech.formatter import SpeechFormatter
from clinic_voice_agent.locale import es_ec


@traced("respond")
async def respond_node(state: VoiceState, runtime: Runtime[CallRuntime]) -> dict[str, Any]:
    """Check the full reply again, format it for voice and close the turn."""
    ctx = require_context(runtime)
    override = state.get("reply_override")
    raw = override if override is not None else state.get("reply")
    text = str(raw) if raw is not None else ""
    risk = int(state.get("risk_score", 0) or 0)
    if not text:
        text = es_ec.GRAPH_BUDGET_FALLBACK
        risk = max(risk, 10)

    exempt = bool(state.get("reply_exempt")) or override is not None
    check = ctx.filter_factory().check(text)
    if check.blocked:
        ctx.audit.append(
            event="policy.blocked_output",
            actor="respond",
            call_id=state.get("call_id"),
            payload={"rule": check.rule or "unknown", "matches": list(check.matches)},
        )
        if ctx.reply_sink is not None:
            await ctx.reply_sink.emit_blocked(check.rule or "blocked")
        text = SAFE_FALLBACK
        exempt = True
        risk += 5

    formatted = SpeechFormatter(ctx.clock).format(text, exempt=exempt)
    spoken = formatted.text or text
    streamed = bool(state.get("streamed"))
    if ctx.reply_sink is not None and (not streamed or override is not None or check.blocked):
        await ctx.reply_sink.emit_sentence(spoken, exempt=exempt, final=True)

    messages: list[AIMessage] = []
    history = state.get("messages", [])
    last_is_ai = bool(history) and isinstance(history[-1], AIMessage)
    last_is_same = last_is_ai and str(history[-1].content) == spoken
    # The agent node already appended its AIMessage; deterministic nodes did not.
    if not last_is_same and not (override is None and last_is_ai):
        messages.append(AIMessage(content=spoken))

    ended = is_goodbye(str(state.get("turn_text", ""))) and state.get("pending_action") is None
    return {
        "messages": messages,
        "reply": spoken,
        "spoken_reply": spoken,
        "reply_exempt": exempt,
        "ended": ended,
        "risk_score": risk,
        "trace_events": [
            {
                "respond": {
                    "violations": list(formatted.violations),
                    "blocked": check.blocked,
                    "streamed": streamed,
                }
            }
        ],
    }


__all__ = ["respond_node"]
