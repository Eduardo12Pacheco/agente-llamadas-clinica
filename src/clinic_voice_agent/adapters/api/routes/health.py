"""Health and readiness endpoints (T14, D27)."""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from clinic_voice_agent import __version__
from clinic_voice_agent.adapters.api.deps import StateDep
from clinic_voice_agent.adapters.api.schemas import HealthOut, ReadyOut, ServiceStatusOut
from clinic_voice_agent.adapters.audio.model_store import ModelStore
from clinic_voice_agent.bootstrap import resource_kb_root

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthOut)
async def health() -> HealthOut:
    """Liveness probe: the process is running."""
    return HealthOut(status="ok", version=__version__)


async def _llm_status(state: StateDep) -> ServiceStatusOut:
    model = state.chat_model
    if model is None:
        return ServiceStatusOut(ok=False, detail="chat model not configured")
    try:
        result = await model.healthcheck()
    except Exception as error:
        return ServiceStatusOut(ok=False, detail=str(error))
    return ServiceStatusOut(ok=bool(result.ok), detail=str(result.detail or ""))


def _stt_status(state: StateDep) -> ServiceStatusOut:
    if state.settings.stt_provider == "fake":
        return ServiceStatusOut(ok=True, detail="fake")
    store = ModelStore.bundled(state.settings.home)
    if store.is_installed("stt", state.settings.stt_model):
        return ServiceStatusOut(ok=True, detail=state.settings.stt_model)
    return ServiceStatusOut(
        ok=False,
        detail=f"model {state.settings.stt_model} not downloaded (clinic-voice voice download stt)",
    )


async def _tts_status(state: StateDep) -> ServiceStatusOut:
    if state.settings.tts_engine == "fake":
        return ServiceStatusOut(ok=True, detail="fake")
    try:
        result = await state.tts.healthcheck()
    except Exception as error:
        return ServiceStatusOut(ok=False, detail=str(error))
    return ServiceStatusOut(ok=bool(result.ok), detail=str(result.detail or ""))


def _vad_status(state: StateDep) -> ServiceStatusOut:
    path = resource_kb_root() / "models" / "silero_vad.onnx"
    if path.is_file():
        return ServiceStatusOut(ok=True, detail="silero")
    return ServiceStatusOut(ok=True, detail="energy fallback")


@router.get("/ready", response_model=ReadyOut)
async def ready(state: StateDep, response: Response) -> ReadyOut:
    """Readiness probe: database plus optional model/speech components."""
    db_ready = state.check_db()
    if not db_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    sip = state.settings.sip_enabled
    return ReadyOut(
        ready=db_ready,
        db=db_ready,
        llm=await _llm_status(state),
        stt=_stt_status(state),
        tts=await _tts_status(state),
        vad=_vad_status(state),
        sip=ServiceStatusOut(ok=False, detail="listener starts in T15" if sip else "disabled"),
    )


__all__ = ["router"]
