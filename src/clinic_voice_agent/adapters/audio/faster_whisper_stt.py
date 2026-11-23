"""faster-whisper STT adapter (T12, S25/D7).

The model is loaded lazily from the checksum-verified store; decoding runs in a
worker thread behind a single-slot semaphore so a call never stalls the event
loop and never runs two transcriptions at once. ``WhisperModel`` is injectable
for tests, which keeps the unit suite model-free.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import numpy as np

from clinic_voice_agent.adapters.audio.model_store import ModelStore
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.models import SttHints, SttInfo, Transcript
from clinic_voice_agent.domain.speech.asr_normalize import is_hallucination, normalize_text

HOTWORDS = (
    "Clínica Dental Ceibo, Urdesa, Samborondón, endodoncia, ortodoncia, "
    "blanqueamiento, limpieza dental, extracción, odontopediatría, "
    "periodoncia, implante, cédula"
)
SAMPLE_RATE = 16000
WARMUP_SECONDS = 0.5

ModelFactory = Callable[[str, str, str, int], Any]


class WhisperLoadError(RuntimeError):
    """faster-whisper (or its model files) could not be loaded."""


def _cuda_device_count() -> int:
    """Return the CUDA device count, or 0 when ctranslate2 is unavailable."""
    try:
        import ctranslate2  # noqa: PLC0415 - optional GPU probe

        return int(ctranslate2.get_cuda_device_count())
    except Exception:  # pragma: no cover - depends on the host GPU stack
        return 0


class FasterWhisperStt:
    """Speech-to-text with faster-whisper and the D7 decoding parameters."""

    def __init__(
        self,
        settings: Settings,
        store: ModelStore,
        *,
        model_factory: ModelFactory | None = None,
        model_dir: Path | None = None,
    ) -> None:
        self._settings = settings
        self._store = store
        self._model_factory = model_factory
        self._model_dir = model_dir
        self._model: Any | None = None
        self._device, self._compute = self._resolve_device_compute()
        self._semaphore = asyncio.Semaphore(1)

    # --- configuration -----------------------------------------------------
    def _resolve_device_compute(self) -> tuple[str, str]:
        device = self._settings.stt_device
        if device == "auto":
            device = "cuda" if _cuda_device_count() > 0 else "cpu"
        compute = self._settings.stt_compute
        if compute == "auto":
            compute = "float16" if device == "cuda" else "int8"
        return device, compute

    def _load_model(self) -> Any:
        """Load (and cache) the Whisper model, wrapping load failures."""
        if self._model is not None:
            return self._model
        if self._model_dir is None:
            self._model_dir = self._store.ensure("stt", self._settings.stt_model)
        factory = self._model_factory
        if factory is None:
            try:
                from faster_whisper import WhisperModel  # noqa: PLC0415 - lazy heavy import
            except ImportError as error:  # pragma: no cover - dependency is pinned
                raise WhisperLoadError(
                    "faster-whisper is not installed; run `uv sync` or install the wheel"
                ) from error
            factory = lambda directory, device, compute, threads: WhisperModel(  # noqa: E731
                directory,
                device=device,
                compute_type=compute,
                cpu_threads=threads,
                num_workers=1,
            )
        try:
            self._model = factory(
                str(self._model_dir),
                self._device,
                self._compute,
                self._settings.stt_cpu_threads,
            )
        except Exception as error:
            # A machine can expose a CUDA device to ctranslate2 while the CUDA
            # runtime libraries (cuBLAS/cuDNN) are missing. The CPU path is
            # mandatory, so auto device falls back instead of failing the call;
            # an explicit CLINIC_STT_DEVICE=cuda still surfaces the error.
            if self._device == "cuda" and self._settings.stt_device == "auto":
                self._device, self._compute = "cpu", "int8"
                try:
                    self._model = factory(
                        str(self._model_dir),
                        self._device,
                        self._compute,
                        self._settings.stt_cpu_threads,
                    )
                except Exception as fallback_error:
                    raise WhisperLoadError(
                        f"could not load the Whisper model: {fallback_error}"
                    ) from fallback_error
            else:
                raise WhisperLoadError(f"could not load the Whisper model: {error}") from error
        return self._model

    # --- port implementation ----------------------------------------------
    async def transcribe(self, pcm16_16k: bytes, *, hints: SttHints | None = None) -> Transcript:
        """Transcribe one PCM16 16 kHz utterance."""
        async with self._semaphore:
            await asyncio.to_thread(self._load_model)
            try:
                return await asyncio.to_thread(self._transcribe_sync, pcm16_16k, hints)
            except Exception as error:
                if (
                    self._settings.stt_device == "auto"
                    and self._device == "cuda"
                    and _is_cuda_runtime_error(error)
                ):
                    self._device, self._compute = "cpu", "int8"
                    self._model = None
                    await asyncio.to_thread(self._load_model)
                    return await asyncio.to_thread(self._transcribe_sync, pcm16_16k, hints)
                raise

    def _transcribe_sync(self, pcm16_16k: bytes, hints: SttHints | None) -> Transcript:
        model = self._load_model()
        audio = np.frombuffer(pcm16_16k, dtype=np.int16).astype(np.float32) / 32768.0
        hotwords = HOTWORDS
        if hints is not None and hints.hotwords:
            hotwords = ", ".join((HOTWORDS, *hints.hotwords))
        started = time.perf_counter()
        segments, _info = model.transcribe(
            audio,
            language=hints.language if hints is not None else "es",
            task="transcribe",
            beam_size=1,
            best_of=1,
            temperature=0.0,
            condition_on_previous_text=False,
            vad_filter=False,
            without_timestamps=True,
            no_speech_threshold=0.6,
            log_prob_threshold=-1.0,
            compression_ratio_threshold=2.4,
            hotwords=hotwords,
        )
        texts: list[str] = []
        logprobs: list[float] = []
        no_speech: list[float] = []
        for segment in _as_segments(segments):
            texts.append(str(getattr(segment, "text", "")))
            logprobs.append(float(getattr(segment, "avg_logprob", 0.0)))
            no_speech.append(float(getattr(segment, "no_speech_prob", 0.0)))
        text = normalize_text("".join(texts))
        avg_logprob = float(np.mean(logprobs)) if logprobs else 0.0
        no_speech_prob = max(no_speech) if no_speech else 0.0
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        if is_hallucination(text, no_speech_prob=no_speech_prob, avg_logprob=avg_logprob):
            text = ""
        return Transcript(
            text=text,
            avg_logprob=avg_logprob,
            no_speech_prob=no_speech_prob,
            duration_ms=int(len(pcm16_16k) / 2 / SAMPLE_RATE * 1000),
            elapsed_ms=elapsed_ms,
        )

    async def warmup(self) -> None:
        """Load the model and transcribe half a second of silence."""
        silence = bytes(int(SAMPLE_RATE * WARMUP_SECONDS) * 2)
        await self.transcribe(silence)

    def describe(self) -> SttInfo:
        return SttInfo(
            provider="faster-whisper",
            model=self._settings.stt_model,
            device=self._device,
            compute=self._compute,
            loaded=self._model is not None,
        )

    @property
    def model_dir(self) -> Path | None:
        """Directory of the loaded model (``None`` until first use)."""
        return self._model_dir


def _is_cuda_runtime_error(error: BaseException) -> bool:
    """Detect missing cuBLAS/cuDNN at decode time on an auto-CUDA host."""
    text = str(error).lower()
    return any(marker in text for marker in ("cublas", "cudnn", "cuda", "gpu"))


def _as_segments(segments: Iterable[Any]) -> Iterable[Any]:
    """Keep the lazy generator contract obvious for type checkers."""
    return segments


__all__ = ["HOTWORDS", "FasterWhisperStt", "WhisperLoadError"]
