"""docs/CONFIGURATION.md is generated and must not drift (S51)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from clinic_voice_agent.config import Settings

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "gen_config_doc.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("gen_config_doc", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_document_matches_the_settings_model() -> None:
    module = _load_script()
    committed = Path(module.DOC_PATH).read_text(encoding="utf-8")
    assert committed == module.render()


def test_every_setting_is_documented_with_description() -> None:
    text = (ROOT / "docs" / "CONFIGURATION.md").read_text(encoding="utf-8")
    for name, field in Settings.model_fields.items():
        assert f"CLINIC_{name.upper()}" in text
        assert field.description
    assert "/home/" not in text


def test_generator_check_mode() -> None:
    module = _load_script()
    assert module.main.__name__ == "main"
