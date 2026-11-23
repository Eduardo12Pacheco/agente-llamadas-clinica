"""UTF-8 forcing on the CLI standard streams (T10)."""

from __future__ import annotations

import sys

from clinic_voice_agent.adapters.cli.main import _force_utf8


class _Stream:
    def __init__(self) -> None:
        self.encoding = "cp1252"

    def reconfigure(self, *, encoding: str) -> None:
        self.encoding = encoding


def test_force_utf8_reconfigures_standard_streams(monkeypatch) -> None:
    stdout, stderr = _Stream(), _Stream()
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr(sys, "stderr", stderr)
    _force_utf8()
    assert stdout.encoding == "utf-8"
    assert stderr.encoding == "utf-8"
