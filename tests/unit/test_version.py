"""The package exposes a PEP 440 version derived from installed metadata."""

from __future__ import annotations

from importlib.metadata import version as metadata_version

import clinic_voice_agent


def test_version_matches_installed_metadata() -> None:
    assert clinic_voice_agent.__version__ == metadata_version("agente-llamadas-clinica")


def test_version_is_the_development_version() -> None:
    assert clinic_voice_agent.__version__ == "0.1.0.dev0"


def test_public_api_exports_version() -> None:
    assert "__version__" in clinic_voice_agent.__all__
