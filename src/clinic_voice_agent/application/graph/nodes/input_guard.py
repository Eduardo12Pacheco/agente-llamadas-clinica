"""Input guardrails node: deterministic checks before any model call (S11, T8)."""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from clinic_voice_agent.application.graph.context import CallRuntime, require_context
from clinic_voice_agent.application.graph.state import (
    VoiceState,
    guardrail_to_dict,
)
from clinic_voice_agent.application.trace import traced
from clinic_voice_agent.domain.policy.guardrails import (
    GuardrailAction,
    GuardrailKind,
    GuardrailResult,
    evaluate_input,
)

_PRIORITY = {
    GuardrailAction.EMERGENCY: 6,
    GuardrailAction.HANDOFF: 5,
    GuardrailAction.BLOCK: 4,
    GuardrailAction.POLICY_SENTENCE: 3,
    GuardrailAction.REDIRECT: 2,
    GuardrailAction.DEESCALATE: 1,
}


def _select(results: list[GuardrailResult]) -> GuardrailResult | None:
    if not results:
        return None
    return max(results, key=lambda result: _PRIORITY.get(result.action, 0))


@traced("input_guard")
async def input_guard_node(state: VoiceState, runtime: Runtime[CallRuntime]) -> dict[str, Any]:
    """Evaluate the caller utterance and record every guardrail match."""
    ctx = require_context(runtime)
    text = str(state.get("turn_text", ""))
    results = evaluate_input(text, now=ctx.clock.now())
    selected = _select(results)
    risk = int(state.get("risk_score", 0) or 0)
    for result in results:
        payload = guardrail_to_dict(result)
        ctx.audit.append(
            event="guardrail.triggered",
            actor="input-guard",
            call_id=state.get("call_id"),
            payload=payload,
        )
        if result.kind is GuardrailKind.INJECTION:
            risk += 3
        elif result.kind is GuardrailKind.ABUSE:
            risk += 1

    emergency = any(result.kind is GuardrailKind.EMERGENCY for result in results)
    return {
        "guardrail": guardrail_to_dict(selected) if selected is not None else None,
        "emergency": emergency,
        "risk_score": risk,
        "trace_events": [
            {
                "input_guard": {
                    "kinds": [result.kind.value for result in results],
                    "matched": [match for result in results for match in result.matched],
                }
            }
        ],
    }


__all__ = ["input_guard_node"]
