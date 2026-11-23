"""Read-only policy inventory for the Ajustes screen (T19, S44)."""

from __future__ import annotations

from fastapi import APIRouter

from clinic_voice_agent.adapters.api.deps import AuthDep
from clinic_voice_agent.adapters.api.schemas import PolicyToolOut
from clinic_voice_agent.domain.models import Risk
from clinic_voice_agent.domain.policy.tools import TOOL_CATALOG

router = APIRouter(prefix="/policy", tags=["policy"])

# Writes whose approval depends on context (cancel < 24 h, second reschedule
# within 24 h); the base risk is medium but the UI must still warn operators.
CONTEXTUAL_APPROVAL_TOOLS = frozenset({"cancel_appointment", "reschedule_appointment"})


@router.get("/tools", response_model=list[PolicyToolOut])
async def list_policy_tools(context: AuthDep) -> list[PolicyToolOut]:
    """Return the deterministic tool permission table (any logged-in role)."""
    del context
    rows: list[PolicyToolOut] = []
    for name in sorted(TOOL_CATALOG):
        spec = TOOL_CATALOG[name]
        rows.append(
            PolicyToolOut(
                tool=spec.name,
                purpose=spec.purpose,
                requires_verified=spec.requires_verified,
                risk=spec.base_risk.value,
                approval=spec.base_risk is Risk.HIGH or name in CONTEXTUAL_APPROVAL_TOOLS,
                readback=spec.requires_readback,
            )
        )
    return rows


__all__ = ["router"]
