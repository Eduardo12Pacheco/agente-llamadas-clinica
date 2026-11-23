"""Text-to-speech preview endpoint for the Ajustes screen (T14)."""

from __future__ import annotations

import io
import wave

from fastapi import APIRouter, HTTPException, Response, status

from clinic_voice_agent.adapters.api.deps import StateDep, WriteAuthDep
from clinic_voice_agent.adapters.api.schemas import TtsPreviewRequest

router = APIRouter(prefix="/tts", tags=["tts"])


@router.post("/preview")
async def preview(payload: TtsPreviewRequest, context: WriteAuthDep, state: StateDep) -> Response:
    """Synthesize at most 160 characters and return a WAV file."""
    del context
    if state.tts is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="tts unavailable"
        )
    try:
        audio = await state.tts.synthesize(payload.text)
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=f"tts failed: {error}"
        ) from error
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(audio.sample_rate)
        handle.writeframes(audio.pcm16)
    return Response(content=buffer.getvalue(), media_type="audio/wav")


__all__ = ["router"]
