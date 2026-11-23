"""Caller turn detector over VAD probabilities (S23, D11).

The detector is a pure state machine: it consumes one speech probability per
32 ms window plus the window audio and emits typed turn events. It never reads
the clock; time is derived from the window count.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from typing import Any

WINDOW_MS = 32


def _ceil_windows(milliseconds: int, window_ms: int) -> int:
    return max(1, math.ceil(milliseconds / window_ms))


@dataclass(frozen=True, slots=True)
class SpeechStarted:
    """A caller turn just opened."""

    speech_ms: int


@dataclass(frozen=True, slots=True)
class SpeechDiscarded:
    """A blip shorter than the minimum speech duration was dropped."""

    speech_ms: int


@dataclass(frozen=True, slots=True)
class BargeIn:
    """The caller interrupted agent playback; a turn is now open."""

    speech_ms: int


@dataclass(frozen=True, slots=True)
class Utterance:
    """A completed caller utterance, ready for STT."""

    pcm: bytes
    speech_ms: int
    trailing_silence_ms: int


TurnEvent = SpeechStarted | SpeechDiscarded | BargeIn | Utterance


@dataclass(frozen=True, slots=True)
class TurnConfig:
    """Window counts derived from the D11 millisecond settings."""

    window_ms: int = WINDOW_MS
    vad_threshold: float = 0.5
    vad_neg_threshold: float = 0.35
    min_speech_windows: int = 6
    end_silence_windows: int = 22
    digits_end_silence_windows: int = 47
    pre_roll_windows: int = 10
    max_utterance_windows: int = 625
    barge_in: bool = True
    barge_threshold: float = 0.7
    barge_min_windows: int = 9
    trailing_silence_windows: int = 6

    def __post_init__(self) -> None:
        if self.window_ms <= 0:
            raise ValueError("window_ms must be positive")
        if not 0.0 <= self.vad_neg_threshold <= self.vad_threshold <= 1.0:
            raise ValueError("vad_neg_threshold must be <= vad_threshold (both in 0..1)")
        if not 0.0 <= self.barge_threshold <= 1.0:
            raise ValueError("barge_threshold must be in 0..1")
        if self.barge_threshold < self.vad_threshold:
            raise ValueError("barge_threshold must be >= vad_threshold")
        for name in (
            "min_speech_windows",
            "end_silence_windows",
            "digits_end_silence_windows",
            "max_utterance_windows",
            "barge_min_windows",
            "trailing_silence_windows",
        ):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        if self.pre_roll_windows < 0:
            raise ValueError("pre_roll_windows must not be negative")

    @classmethod
    def from_settings(cls, settings: Any) -> TurnConfig:
        """Build the window counts from any settings-like object (D11)."""
        window_ms = WINDOW_MS
        return cls(
            window_ms=window_ms,
            vad_threshold=float(settings.vad_threshold),
            vad_neg_threshold=float(settings.vad_neg_threshold),
            min_speech_windows=_ceil_windows(int(settings.min_speech_ms), window_ms),
            end_silence_windows=_ceil_windows(int(settings.end_silence_ms), window_ms),
            digits_end_silence_windows=_ceil_windows(
                int(settings.end_silence_digits_ms), window_ms
            ),
            pre_roll_windows=(
                0
                if int(settings.pre_roll_ms) == 0
                else _ceil_windows(int(settings.pre_roll_ms), window_ms)
            ),
            max_utterance_windows=_ceil_windows(int(settings.max_utterance_ms), window_ms),
            barge_in=bool(settings.barge_in),
            barge_threshold=float(settings.barge_in_threshold),
            barge_min_windows=_ceil_windows(int(settings.barge_in_min_ms), window_ms),
        )


class TurnDetector:
    """Consume VAD windows and emit speech-start, barge-in and utterance events."""

    def __init__(self, config: TurnConfig | None = None) -> None:
        self.config = config or TurnConfig()
        self._history: deque[bytes] = deque(maxlen=self.config.pre_roll_windows)
        self._reset_turn()

    @property
    def active(self) -> bool:
        return self._active

    @property
    def buffer_windows(self) -> int:
        return len(self._buffer)

    def reset(self) -> None:
        """Drop any in-flight turn and all pre-roll history."""
        self._history.clear()
        self._reset_turn()

    def _reset_turn(self) -> None:
        self._history.clear()
        self._active = False
        self._buffer: list[bytes] = []
        self._speech_ms = 0
        self._silence_count = 0
        self._in_silence = False
        self._last_speech_index = -1
        self._run: list[bytes] = []
        self._run_preroll: list[bytes] = []
        self._barge_run: list[bytes] = []
        self._barge_preroll: list[bytes] = []

    def _open(
        self,
        events: list[TurnEvent],
        *,
        preroll: list[bytes],
        run: list[bytes],
        barge: bool,
    ) -> None:
        self._active = True
        self._buffer = [*preroll, *run]
        self._speech_ms = len(run) * self.config.window_ms
        self._last_speech_index = len(self._buffer) - 1
        self._silence_count = 0
        self._in_silence = False
        self._run = []
        self._run_preroll = []
        self._barge_run = []
        self._barge_preroll = []
        if barge:
            events.append(BargeIn(speech_ms=self._speech_ms))
        else:
            events.append(SpeechStarted(speech_ms=self._speech_ms))

    def push(
        self,
        prob: float,
        window_pcm: bytes,
        *,
        agent_speaking: bool = False,
        digits_mode: bool = False,
    ) -> list[TurnEvent]:
        """Feed one VAD probability and its PCM window; return new events."""
        if not 0.0 <= prob <= 1.0:
            raise ValueError("probability must be in 0..1")
        if not window_pcm:
            raise ValueError("window_pcm must not be empty")
        events: list[TurnEvent] = []
        if self._active:
            self._push_active(prob, window_pcm, digits_mode, events)
            return events
        if agent_speaking:
            self._push_barge(prob, window_pcm, events)
            return events
        self._push_idle(prob, window_pcm, events)
        return events

    def _push_idle(self, prob: float, window_pcm: bytes, events: list[TurnEvent]) -> None:
        if prob >= self.config.vad_threshold:
            if not self._run:
                self._run_preroll = list(self._history)
            self._run.append(window_pcm)
            if len(self._run) >= self.config.min_speech_windows:
                self._open(
                    events,
                    preroll=self._run_preroll,
                    run=self._run,
                    barge=False,
                )
        elif self._run:
            events.append(SpeechDiscarded(speech_ms=len(self._run) * self.config.window_ms))
            self._run = []
            self._run_preroll = []
        self._history.append(window_pcm)

    def _push_barge(self, prob: float, window_pcm: bytes, events: list[TurnEvent]) -> None:
        if self.config.barge_in and prob >= self.config.barge_threshold:
            if not self._barge_run:
                self._barge_preroll = list(self._history)
            self._barge_run.append(window_pcm)
            if len(self._barge_run) >= self.config.barge_min_windows:
                self._open(
                    events,
                    preroll=self._barge_preroll,
                    run=self._barge_run,
                    barge=True,
                )
        else:
            self._barge_run = []
            self._barge_preroll = []
        self._history.append(window_pcm)

    def _push_active(
        self,
        prob: float,
        window_pcm: bytes,
        digits_mode: bool,
        events: list[TurnEvent],
    ) -> None:
        self._buffer.append(window_pcm)
        if not self._in_silence:
            if prob < self.config.vad_neg_threshold:
                self._in_silence = True
                self._silence_count = 1
            else:
                self._speech_ms += self.config.window_ms
                self._last_speech_index = len(self._buffer) - 1
        elif prob < self.config.vad_neg_threshold:
            self._silence_count += 1
        elif prob >= self.config.vad_threshold:
            self._in_silence = False
            self._silence_count = 0
            self._speech_ms += self.config.window_ms
            self._last_speech_index = len(self._buffer) - 1

        if len(self._buffer) >= self.config.max_utterance_windows:
            self._emit_utterance(events)
            return
        silence_limit = (
            self.config.digits_end_silence_windows
            if digits_mode
            else self.config.end_silence_windows
        )
        if self._in_silence and self._silence_count >= silence_limit:
            self._emit_utterance(events)

    def _emit_utterance(self, events: list[TurnEvent]) -> None:
        trailing = min(self._silence_count, self.config.trailing_silence_windows)
        end = min(len(self._buffer), self._last_speech_index + 1 + trailing)
        pcm = b"".join(self._buffer[:end])
        if self._speech_ms < self.config.min_speech_windows * self.config.window_ms:
            events.append(SpeechDiscarded(speech_ms=self._speech_ms))
        else:
            events.append(
                Utterance(
                    pcm=pcm,
                    speech_ms=self._speech_ms,
                    trailing_silence_ms=trailing * self.config.window_ms,
                )
            )
        self._reset_turn()


__all__ = [
    "BargeIn",
    "SpeechDiscarded",
    "SpeechStarted",
    "TurnConfig",
    "TurnDetector",
    "TurnEvent",
    "Utterance",
]
