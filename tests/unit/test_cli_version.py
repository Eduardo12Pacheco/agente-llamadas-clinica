"""The ``clinic-voice`` CLI exposes a documented ``version`` command."""

from __future__ import annotations

import sys

import pytest
from typer.testing import CliRunner

from clinic_voice_agent import __main__ as module
from clinic_voice_agent.adapters.cli.main import app


def test_version_command_prints_name_and_version() -> None:
    result = CliRunner().invoke(app, ["version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == "clinic-voice 0.1.0.dev0"


def test_help_documents_the_version_command() -> None:
    result = CliRunner().invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "version" in result.stdout


def test_python_module_entrypoint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["clinic-voice", "version"])
    with pytest.raises(SystemExit) as excinfo:
        module.main()
    assert excinfo.value.code == 0
