"""Speech component construction for API sessions with graceful fallback (T14)."""

from __future__ import annotations

from clinic_voice_agent.adapters.api.deps import AppState
from clinic_voice_agent.adapters.audio.fake_tts import FakeTts
from clinic_voice_agent.adapters.audio.model_store import ModelStore
from clinic_voice_agent.adapters.audio.scripted_stt import ScriptedStt
from clinic_voice_agent.bootstrap import VoiceComponents, build_voice_components


async def build_session_components(state: AppState) -> tuple[VoiceComponents, list[str]]:
    """Build STT/TTS/VAD, replacing missing models with deterministic fakes."""
    degraded: list[str] = []
    components = build_voice_components(state.settings)
    if state.settings.stt_provider != "fake":
        store = ModelStore.bundled(state.settings.home)
        if not store.is_installed("stt", state.settings.stt_model):
            components = VoiceComponents(
                stt=ScriptedStt([], strict=False),
                tts=components.tts,
                vad=components.vad,
            )
            degraded.append("stt")
    if state.settings.tts_engine != "fake":
        status = await components.tts.healthcheck()
        if not status.ok:
            components = VoiceComponents(
                stt=components.stt,
                tts=FakeTts(state.clock),
                vad=components.vad,
            )
            degraded.append("tts")
    return components, degraded


__all__ = ["build_session_components"]
