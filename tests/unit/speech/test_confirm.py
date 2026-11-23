"""Table tests for confirmation and goodbye classification (S18, D16)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from clinic_voice_agent.domain.speech.confirm import classify_confirmation, is_goodbye

VECTORS: dict[str, Any] = yaml.safe_load(
    (Path(__file__).parent.parent.parent / "fixtures" / "speech_vectors.yaml").read_text(
        encoding="utf-8"
    )
)


@pytest.mark.parametrize("case", VECTORS["confirmations"], ids=lambda c: c["text"])
def test_classify_confirmation_vectors(case: dict[str, Any]) -> None:
    assert classify_confirmation(case["text"]) == case["result"]


@pytest.mark.parametrize("case", VECTORS["goodbyes"], ids=lambda c: c["text"])
def test_is_goodbye_vectors(case: dict[str, Any]) -> None:
    assert is_goodbye(case["text"]) is case["result"]
