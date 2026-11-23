"""Structured logging: JSON/pretty rendering and PII redaction (D22, D25)."""

from __future__ import annotations

import json

import pytest
import structlog

from clinic_voice_agent.config import Settings
from clinic_voice_agent.logging import bind_call, clear_call, configure_logging, redact_event


class _Logger:
    pass


def test_redact_event_walks_nested_structures() -> None:
    event = {
        "event": "call started",
        "cedula": "2801234564",
        "phone": "+593 99 000 1001",
        "email": "ana@paciente.example",
        "api_key": "sk-" + "a" * 30,
        "nested": {"spoken": "cero uno dos tres cuatro cinco seis", "ok": 1},
        "items": ["dos ocho cero uno dos tres cuatro cinco seis cuatro"],
        "count": 3,
        "flag": True,
        "nothing": None,
    }
    clean = redact_event(_Logger(), "info", event)
    assert clean["cedula"] == "[CÉDULA]"
    assert clean["phone"] == "[TELÉFONO]"
    assert clean["email"] == "[EMAIL]"
    assert clean["api_key"] == "[REDACTED_KEY]"
    assert clean["nested"] == {"spoken": "[NÚMERO]", "ok": 1}
    assert clean["items"] == ["[NÚMERO]"]
    assert clean["count"] == 3
    assert clean["flag"] is True
    assert clean["nothing"] is None


def test_redact_event_ignores_non_mapping_values() -> None:
    event = {"path": 1, "obj": object()}
    clean = redact_event(_Logger(), "info", event)  # type: ignore[arg-type]
    assert clean["path"] == 1
    assert clean["obj"] is not None


@pytest.fixture(autouse=True)
def _reset_structlog() -> None:
    structlog.reset_defaults()
    yield
    structlog.reset_defaults()
    clear_call()


def test_json_logging_redacts_and_includes_timestamp(tmp_path, capsys) -> None:
    settings = Settings(home=tmp_path, log_format="json")
    configure_logging(settings)
    logger = structlog.get_logger("test")
    bind_call("call-123")
    logger.info("patient verified", cedula="2801234564", phone="+593 99 000 1001")
    out = capsys.readouterr().err
    payload = json.loads(out.strip().splitlines()[-1])
    assert payload["event"] == "patient verified"
    assert payload["cedula"] == "[CÉDULA]"
    assert payload["phone"] == "[TELÉFONO]"
    assert payload["call_id"] == "call-123"
    assert payload["level"] == "info"
    assert payload["timestamp"]


def test_console_logging_is_not_json(tmp_path, capsys) -> None:
    settings = Settings(home=tmp_path, log_format="console")
    configure_logging(settings)
    structlog.get_logger("test").warning("hello console", flag=True)
    out = capsys.readouterr().err
    assert "hello console" in out
    with pytest.raises(json.JSONDecodeError):
        json.loads(out.strip())


def test_log_level_is_applied(tmp_path, capsys) -> None:
    settings = Settings(home=tmp_path, log_format="json", log_level="WARNING")
    configure_logging(settings)
    logger = structlog.get_logger("test")
    logger.info("hidden")
    logger.warning("shown")
    events = [json.loads(line)["event"] for line in capsys.readouterr().err.splitlines() if line]
    assert events == ["shown"]
