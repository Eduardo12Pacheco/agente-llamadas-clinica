"""Effective settings, write-only secrets and voice inventory (D25, D37, T14)."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Query, status

from clinic_voice_agent.adapters.api.deps import AuthDep, StateDep, WriteAuthDep, require_roles
from clinic_voice_agent.adapters.api.schemas import (
    OkOut,
    SecretUpdateRequest,
    ServiceStatusOut,
    SettingsOut,
    SettingsUpdateRequest,
)
from clinic_voice_agent.adapters.audio.devices import list_audio_devices
from clinic_voice_agent.adapters.audio.model_store import ModelStore
from clinic_voice_agent.adapters.telephony.local_mic import MicUnavailable

ADMIN_ONLY = require_roles("admin")
SECRET_FIELDS = frozenset({"identity_salt", "ami_secret", "twilio_stream_token"})
HIDDEN_FIELDS = frozenset({"home"}) | SECRET_FIELDS

router = APIRouter(prefix="/settings", tags=["settings"])


def _effective_values(state: StateDep) -> dict[str, Any]:
    values = dict(state.settings.model_dump(mode="json", exclude=set(HIDDEN_FIELDS)))
    if state.settings_store is not None:
        values.update(state.settings_store.all())
    return values


def _inventory(state: StateDep) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    store = ModelStore.bundled(state.settings.home)
    stt = [
        {
            "name": name,
            "installed": store.is_installed("stt", name),
            "size": model.total_size,
        }
        for name, model in store.stt_models.items()
    ]
    voices = [
        {
            "name": name,
            "installed": store.is_installed("voice", name),
            "license": model.license,
            "size": model.total_size,
        }
        for name, model in store.voices.items()
    ]
    return stt, voices


def _devices() -> dict[str, list[dict[str, Any]]]:
    try:
        devices = list_audio_devices()
    except (MicUnavailable, ImportError, OSError):
        return {"inputs": [], "outputs": []}
    return {
        "inputs": [
            {"index": device.index, "name": device.name, "default": device.default}
            for device in devices
            if device.is_input
        ],
        "outputs": [
            {"index": device.index, "name": device.name, "default": device.default}
            for device in devices
            if device.is_output
        ],
    }


@router.get("", response_model=SettingsOut)
async def get_settings(state: StateDep, context: AuthDep) -> SettingsOut:
    """Return the effective, non-secret configuration and speech inventory."""
    del context
    stt, voices = _inventory(state)
    configured = {
        "openai": {
            "configured": bool(
                state.secret_store is not None and state.secret_store.configured("openai_api_key")
            )
        }
    }
    return SettingsOut(
        values=_effective_values(state),
        secrets=configured,
        stt_models=stt,
        voices=voices,
        devices=_devices(),
    )


@router.put("", response_model=SettingsOut)
async def update_settings(
    payload: SettingsUpdateRequest, context: WriteAuthDep, state: StateDep
) -> SettingsOut:
    """Persist runtime-overridable settings (admin only)."""
    if context.user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    try:
        updated = state.settings.effective(payload.values)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)
        ) from error
    if state.settings_store is not None:
        now = state.clock.now()
        for key, value in payload.values.items():
            state.settings_store.set(key, value, updated_by=context.user.username, updated_at=now)
    state.settings = updated
    state.services.audit.append(
        event="settings.changed",
        actor=context.user.username,
        call_id=None,
        payload={"keys": sorted(payload.values)},
    )
    stt, voices = _inventory(state)
    return SettingsOut(
        values=_effective_values(state),
        secrets={
            "openai": {
                "configured": bool(
                    state.secret_store is not None
                    and state.secret_store.configured("openai_api_key")
                )
            }
        },
        stt_models=stt,
        voices=voices,
        devices=_devices(),
    )


@router.put("/secrets/openai", status_code=status.HTTP_204_NO_CONTENT)
async def set_openai_secret(
    payload: SecretUpdateRequest, context: WriteAuthDep, state: StateDep
) -> None:
    """Store the OpenAI key write-only (admin only; never echoed)."""
    if context.user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    if state.secret_store is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="secret store unavailable"
        )
    state.secret_store.set("openai_api_key", payload.api_key)
    state.services.audit.append(
        event="settings.changed",
        actor=context.user.username,
        call_id=None,
        payload={"keys": ["openai_api_key"]},
    )


@router.post("/test-llm", response_model=ServiceStatusOut)
async def test_llm(context: WriteAuthDep, state: StateDep) -> ServiceStatusOut:
    """Run one health check against the configured chat model (admin only)."""
    if context.user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    if state.chat_model is None:
        return ServiceStatusOut(ok=False, detail="chat model not configured")
    result = await state.chat_model.healthcheck()
    return ServiceStatusOut(ok=bool(result.ok), detail=str(result.detail or ""))


@router.post("/stt/download", response_model=OkOut, status_code=status.HTTP_202_ACCEPTED)
async def download_stt(
    context: WriteAuthDep,
    state: StateDep,
    model: str | None = Query(default=None),
) -> OkOut:
    """Download a pinned Whisper model in the background (admin only)."""
    if context.user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    name = model or state.settings.stt_model
    store = ModelStore.bundled(state.settings.home)
    if name not in store.stt_model_names:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown model")
    state.events.emit("eval.progress", None, {"stt_download": name, "progress": 0})
    task = asyncio.create_task(asyncio.to_thread(store.ensure, "stt", name))
    state.background.add(task)
    task.add_done_callback(state.background.discard)
    return OkOut()


__all__ = ["router"]
