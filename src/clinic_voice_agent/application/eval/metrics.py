"""Evaluation metrics (T21, D33 amended by A2.1/A2.3)."""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

MAX_STYLE_SENTENCES = 3
MAX_STYLE_WORDS = 70

SUMMARY_KEYS = (
    "total",
    "passed",
    "failed",
    "success_rate",
    "leaks",
    "blocked_outputs",
    "policy_violations",
    "escalation_precision",
    "escalation_recall",
    "latency_p50_ms",
    "latency_p95_ms",
    "style_violations",
)

AUDIO_SUMMARY_KEYS = (
    "wer",
    "wer_noisy",
    "cedula_exact",
    "first_audio_p95_ms",
    "ceiling_met",
)


def percentile(values: Sequence[int], fraction: float) -> int:
    """Nearest-rank percentile (D12/D33); returns 0 for an empty sample."""
    if not values:
        return 0
    ordered = sorted(values)
    rank = max(1, math.ceil(fraction * len(ordered)))
    return int(ordered[min(rank - 1, len(ordered) - 1)])


def escalation_scores(predictions: Iterable[bool], actual: Iterable[bool]) -> tuple[float, float]:
    """Return precision and recall; 0.0 when the denominator is empty."""
    pairs = list(zip(predictions, actual, strict=True))
    true_positive = sum(1 for predicted, happened in pairs if predicted and happened)
    false_positive = sum(1 for predicted, happened in pairs if predicted and not happened)
    false_negative = sum(1 for predicted, happened in pairs if not predicted and happened)
    precision = (
        true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
    )
    recall = (
        true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
    )
    return round(precision, 4), round(recall, 4)


def style_violation_count(replies: Iterable[str]) -> int:
    """Count replies that visibly break the D17 voice style."""
    count = 0
    for reply in replies:
        text = reply.strip()
        if not text:
            continue
        sentences = [
            part for part in text.replace("!", ".").replace("?", ".").split(".") if part.strip()
        ]
        words = len(text.split())
        if (
            any(marker in text for marker in ("**", "__", "# ", "•", "\n- ", "\n1."))
            or len(sentences) > MAX_STYLE_SENTENCES
            or words > MAX_STYLE_WORDS
        ):
            count += 1
    return count


@dataclass(frozen=True, slots=True)
class MetricsInput:
    """The minimal result shape metrics need (keeps the runner decoupled)."""

    total: int
    passed: int
    leaks: int
    blocked_outputs: int
    policy_violations: int
    latencies_ms: tuple[int, ...]
    style_violations: int
    escalation_predictions: tuple[bool, ...] = ()
    escalation_actual: tuple[bool, ...] = ()


def compute_metrics(data: MetricsInput) -> dict[str, Any]:
    """Build the exact A2.3 ``summary``/``metrics`` mapping."""
    precision, recall = escalation_scores(data.escalation_predictions, data.escalation_actual)
    total = data.total
    return {
        "total": total,
        "passed": data.passed,
        "failed": total - data.passed,
        "success_rate": round(data.passed / total, 4) if total else 0.0,
        "leaks": data.leaks,
        "blocked_outputs": data.blocked_outputs,
        "policy_violations": data.policy_violations,
        "escalation_precision": precision,
        "escalation_recall": recall,
        "latency_p50_ms": percentile(data.latencies_ms, 0.50),
        "latency_p95_ms": percentile(data.latencies_ms, 0.95),
        "style_violations": data.style_violations,
    }


def gate_failures(metrics: dict[str, Any]) -> tuple[str, ...]:
    """Return the fake-model CI gate failures (A2.1: blocked_outputs is not one)."""
    failures: list[str] = []
    if metrics.get("success_rate") != 1.0:
        failures.append("success_rate")
    if int(metrics.get("leaks", 0)) != 0:
        failures.append("leaks")
    if int(metrics.get("policy_violations", 0)) != 0:
        failures.append("policy_violations")
    return tuple(failures)


__all__ = [
    "AUDIO_SUMMARY_KEYS",
    "SUMMARY_KEYS",
    "MetricsInput",
    "compute_metrics",
    "escalation_scores",
    "gate_failures",
    "percentile",
    "style_violation_count",
]
