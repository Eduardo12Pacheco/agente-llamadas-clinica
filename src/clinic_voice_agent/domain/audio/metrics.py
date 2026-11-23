"""Nearest-rank percentiles and per-turn latency metrics (S29, D12)."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

_MAX_PERCENT = 100.0
_LATENCY_STAGES = (
    "endpoint_ms",
    "stt_ms",
    "llm_first_token_ms",
    "llm_total_ms",
    "tts_first_chunk_ms",
    "first_audio_ms",
)


def percentile(values: Sequence[float], p: float) -> float:
    """Nearest-rank percentile (D12): rank = ceil(p / 100 * n), 1-based."""
    if not 0.0 <= p <= _MAX_PERCENT:
        raise ValueError("percentile must be in 0..100")
    if not values:
        return 0.0
    ordered = sorted(float(value) for value in values)
    rank = max(1, math.ceil(p / 100.0 * len(ordered)))
    return ordered[min(rank, len(ordered)) - 1]


@dataclass(frozen=True, slots=True)
class TurnLatency:
    """D12 latency fields for one caller turn, all in milliseconds."""

    endpoint_ms: float
    stt_ms: float
    llm_first_token_ms: float
    llm_total_ms: float
    tts_first_chunk_ms: float
    first_audio_ms: float

    @property
    def perceived_ms(self) -> float:
        """Endpoint wait plus time to first agent audio."""
        return self.endpoint_ms + self.first_audio_ms


class LatencyAggregator:
    """Collect turn latencies and summarize each stage with p50/p95/mean."""

    def __init__(self) -> None:
        self._turns: list[dict[str, float]] = []

    @property
    def turns(self) -> list[dict[str, float]]:
        return [dict(turn) for turn in self._turns]

    def add(self, turn: TurnLatency | Mapping[str, Any]) -> None:
        """Add a typed turn or a mapping with any subset of the D12 stages."""
        if isinstance(turn, TurnLatency):
            values = {stage: float(getattr(turn, stage)) for stage in _LATENCY_STAGES}
            values["perceived_ms"] = turn.perceived_ms
            self._turns.append(values)
            return
        stages = (*_LATENCY_STAGES, "perceived_ms")
        self._turns.append({stage: float(turn[stage]) for stage in stages if stage in turn})

    def summary(self) -> dict[str, dict[str, float]]:
        """Return ``{stage: {p50, p95, mean, n}}`` for stages with samples."""
        stages = (*_LATENCY_STAGES, "perceived_ms")
        summary: dict[str, dict[str, float]] = {}
        for stage in stages:
            values = [turn[stage] for turn in self._turns if stage in turn]
            if values:
                summary[stage] = _summarize(values)
        return summary


def _summarize(values: list[float]) -> dict[str, float]:
    return {
        "p50": percentile(values, 50),
        "p95": percentile(values, 95),
        "mean": sum(values) / len(values),
        "n": float(len(values)),
    }


__all__ = ["LatencyAggregator", "TurnLatency", "percentile"]
