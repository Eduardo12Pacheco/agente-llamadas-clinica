"""Nearest-rank percentiles and per-turn latency metrics (S29, D12)."""

from __future__ import annotations

import pytest

from clinic_voice_agent.domain.audio.metrics import (
    LatencyAggregator,
    TurnLatency,
    percentile,
)


def test_nearest_rank_percentile() -> None:
    values = [10.0, 20.0, 30.0, 40.0]
    assert percentile(values, 50) == 20.0
    assert percentile(values, 1) == 10.0
    assert percentile(values, 95) == 40.0
    assert percentile(values, 100) == 40.0
    assert percentile([7.0], 50) == 7.0
    assert percentile([], 50) == 0.0


def test_percentile_does_not_mutate_or_require_sorted_input() -> None:
    values = [40.0, 10.0, 30.0, 20.0]
    assert percentile(values, 50) == 20.0
    assert values == [40.0, 10.0, 30.0, 20.0]


def test_percentile_rejects_out_of_range_values() -> None:
    with pytest.raises(ValueError, match="percentile"):
        percentile([1.0], -1)
    with pytest.raises(ValueError, match="percentile"):
        percentile([1.0], 101)


def test_turn_latency_computes_perceived_time() -> None:
    turn = TurnLatency(
        endpoint_ms=700,
        stt_ms=250,
        llm_first_token_ms=120,
        llm_total_ms=640,
        tts_first_chunk_ms=180,
        first_audio_ms=980,
    )
    assert turn.perceived_ms == 1680
    assert turn.perceived_ms == turn.endpoint_ms + turn.first_audio_ms


def test_aggregator_summarizes_stages_with_nearest_rank() -> None:
    aggregator = LatencyAggregator()
    for endpoint, stt in [(100, 10), (200, 20), (300, 30), (400, 40)]:
        aggregator.add(
            TurnLatency(
                endpoint_ms=float(endpoint),
                stt_ms=float(stt),
                llm_first_token_ms=50,
                llm_total_ms=500,
                tts_first_chunk_ms=60,
                first_audio_ms=float(endpoint + stt + 60),
            )
        )
    summary = aggregator.summary()
    assert summary["endpoint_ms"]["n"] == 4
    assert summary["endpoint_ms"]["p50"] == 200.0
    assert summary["endpoint_ms"]["p95"] == 400.0
    assert summary["endpoint_ms"]["mean"] == 250.0
    assert summary["perceived_ms"]["p95"] == 900.0
    assert set(summary) == {
        "endpoint_ms",
        "stt_ms",
        "llm_first_token_ms",
        "llm_total_ms",
        "tts_first_chunk_ms",
        "first_audio_ms",
        "perceived_ms",
    }


def test_aggregator_empty_summary_is_empty() -> None:
    aggregator = LatencyAggregator()
    assert aggregator.summary() == {}
    assert aggregator.turns == []


def test_aggregator_accepts_turn_mappings_and_ignores_missing_values() -> None:
    aggregator = LatencyAggregator()
    aggregator.add({"endpoint_ms": 700.0, "stt_ms": 250.0})
    summary = aggregator.summary()
    assert summary["endpoint_ms"]["n"] == 1
    assert "llm_total_ms" not in summary
