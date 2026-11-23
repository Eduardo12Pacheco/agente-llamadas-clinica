"""Piper HTTP adapter: WAV parsing, retries and health check (T12, S26)."""

from __future__ import annotations

import io
import json
import wave

import httpx
import pytest
import respx

from clinic_voice_agent.adapters.audio.piper_http_tts import PiperHttpTts, TtsError
from clinic_voice_agent.domain.models import VoiceSpec


def _wav_bytes(*, sample_rate: int = 22050, channels: int = 1, width: int = 2) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(width)
        handle.setframerate(sample_rate)
        handle.writeframes(b"\x00\x01" * 100)
    return buffer.getvalue()


def _adapter() -> PiperHttpTts:
    return PiperHttpTts(
        base_url="http://tts.test",
        voice="es_ES-davefx-medium",
        speaker_id=None,
        length_scale=1.1,
    )


@respx.mock
async def test_synthesize_posts_text_and_parses_wav() -> None:
    route = respx.post("http://tts.test/synthesize").mock(
        return_value=httpx.Response(200, content=_wav_bytes())
    )
    audio = await _adapter().synthesize("Hola, buenos días.")

    assert route.called
    request = route.calls[0].request
    assert request.headers["content-type"] == "application/json"
    assert json.loads(request.content)["text"] == "Hola, buenos días."
    assert audio.sample_rate == 22050
    assert len(audio.pcm16) == 200


@respx.mock
async def test_voice_override_sends_speaker_and_length_scale() -> None:
    route = respx.post("http://tts.test/synthesize").mock(
        return_value=httpx.Response(200, content=_wav_bytes())
    )
    await _adapter().synthesize(
        "Hola", voice=VoiceSpec(name="es_ES-sharvard-medium", speaker_id=1, length_scale=0.9)
    )
    body = json.loads(route.calls[0].request.content)
    assert body["length_scale"] == 0.9
    assert body["speaker_id"] == 1


@respx.mock
async def test_retries_once_after_a_connection_error() -> None:
    route = respx.post("http://tts.test/synthesize").mock(
        side_effect=[
            httpx.ConnectError("boom"),
            httpx.Response(200, content=_wav_bytes()),
        ]
    )
    audio = await _adapter().synthesize("Hola")
    assert route.call_count == 2
    assert audio.sample_rate == 22050


@respx.mock
async def test_gives_up_after_a_second_connection_error() -> None:
    route = respx.post("http://tts.test/synthesize").mock(
        side_effect=[httpx.ConnectError("boom"), httpx.ConnectError("boom again")]
    )
    with pytest.raises(TtsError, match="Piper"):
        await _adapter().synthesize("Hola")
    assert route.call_count == 2


@respx.mock
async def test_server_error_is_reported() -> None:
    respx.post("http://tts.test/synthesize").mock(return_value=httpx.Response(500))
    with pytest.raises(TtsError, match="500"):
        await _adapter().synthesize("Hola")


@respx.mock
async def test_stereo_wav_is_rejected() -> None:
    respx.post("http://tts.test/synthesize").mock(
        return_value=httpx.Response(200, content=_wav_bytes(channels=2))
    )
    with pytest.raises(TtsError, match="mono"):
        await _adapter().synthesize("Hola")


@respx.mock
async def test_non_16_bit_wav_is_rejected() -> None:
    respx.post("http://tts.test/synthesize").mock(
        return_value=httpx.Response(200, content=_wav_bytes(width=1))
    )
    with pytest.raises(TtsError, match="16-bit"):
        await _adapter().synthesize("Hola")


@respx.mock
async def test_malformed_wav_is_rejected() -> None:
    respx.post("http://tts.test/synthesize").mock(
        return_value=httpx.Response(200, content=b"not a wav")
    )
    with pytest.raises(TtsError, match="WAV"):
        await _adapter().synthesize("Hola")


@respx.mock
async def test_healthcheck_uses_info_endpoint() -> None:
    respx.get("http://tts.test/info").mock(return_value=httpx.Response(200, json={"ok": True}))
    status = await _adapter().healthcheck()
    assert status.ok is True
    assert "tts.test" in status.detail


@respx.mock
async def test_healthcheck_reports_failures_without_raising() -> None:
    respx.get("http://tts.test/info").mock(side_effect=httpx.ConnectError("down"))
    status = await _adapter().healthcheck()
    assert status.ok is False
    assert status.detail


def test_describe_names_the_engine_and_voice() -> None:
    info = _adapter().describe()
    assert info.engine == "piper-http"
    assert info.voice == "es_ES-davefx-medium"
    assert info.base_url == "http://tts.test"
