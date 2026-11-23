"""SIP status placeholder consumed by the Ajustes screen (T14; live data in T15)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from clinic_voice_agent.adapters.api.deps import AuthDep, StateDep

router = APIRouter(prefix="/sip", tags=["sip"])


@router.get("/status")
async def sip_status(state: StateDep, context: AuthDep) -> dict[str, Any]:
    """Report the listener and endpoints; the real probes arrive with T15."""
    del context
    enabled = state.settings.sip_enabled
    return {
        "enabled": enabled,
        "audiosocket_listening": False,
        "ami_ok": False,
        "endpoints": {"100": "offline", "300": "offline"},
        "detail": "listener arrives in T15" if enabled else "disabled",
    }


__all__ = ["router"]
