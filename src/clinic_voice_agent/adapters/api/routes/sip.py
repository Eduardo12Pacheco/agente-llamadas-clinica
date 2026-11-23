"""Live SIP / AudioSocket status for the Ajustes screen (T15)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from clinic_voice_agent.adapters.api.deps import AuthDep, StateDep

router = APIRouter(prefix="/sip", tags=["sip"])


@router.get("/status")
async def sip_status(state: StateDep, context: AuthDep) -> dict[str, Any]:
    """Report the listener and the configured softphone endpoints."""
    del context
    enabled = state.settings.sip_enabled
    listening = bool(state.audiosocket is not None and state.audiosocket.listening)
    endpoints = {"100": "offline", "300": "offline"}
    ami_ok = False
    detail = "disabled" if not enabled else ""
    if state.ami is not None:
        result = await state.ami.status()
        ami_ok = bool(result.ok)
        if result.ok:
            endpoints.update(dict(result.endpoints))
        else:
            detail = result.detail
    elif enabled:
        detail = "AMI secret not configured"
    return {
        "enabled": enabled,
        "audiosocket_listening": listening,
        "ami_ok": ami_ok,
        "endpoints": endpoints,
        "detail": detail,
    }


__all__ = ["router"]
