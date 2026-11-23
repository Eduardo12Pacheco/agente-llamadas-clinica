"""Word and character error rate metrics with no third-party dependency (S18, D34)."""

from __future__ import annotations

from collections.abc import Sequence


def _edit_distance(reference: Sequence[str], hypothesis: Sequence[str]) -> int:
    """Levenshtein distance between two token/character sequences."""
    previous = list(range(len(hypothesis) + 1))
    for ref_index, ref_item in enumerate(reference, start=1):
        current = [ref_index]
        for hyp_index, hyp_item in enumerate(hypothesis, start=1):
            insert = current[hyp_index - 1] + 1
            delete = previous[hyp_index] + 1
            substitute = previous[hyp_index - 1] + (ref_item != hyp_item)
            current.append(min(insert, delete, substitute))
        previous = current
    return previous[-1]


def _rate(reference: Sequence[str], hypothesis: Sequence[str]) -> float:
    if not reference:
        return 0.0 if not hypothesis else 1.0
    return _edit_distance(reference, hypothesis) / len(reference)


def word_error_rate(reference: str, hypothesis: str) -> float:
    """Word-level Levenshtein WER; total for empty inputs."""
    return _rate(reference.split(), hypothesis.split())


def cer(reference: str, hypothesis: str) -> float:
    """Character-level Levenshtein error rate; total for empty inputs."""
    return _rate(list(reference), list(hypothesis))
