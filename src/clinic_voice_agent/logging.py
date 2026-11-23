"""Structured logging with mandatory PII redaction (D22, D25).

The same configuration is used by ``serve`` (JSON) and ``chat`` (pretty); the
renderer is chosen from ``log_format`` (``auto`` = JSON when the stream is not a
TTY). Every string value of every event passes through :func:`redact`, so
cédulas, phones, emails, dates and API keys never reach a log sink.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import MutableMapping
from typing import Any, TextIO

import structlog

from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.policy.redaction import redact

_EVENT_KEY = "event"


def _redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {key: _redact_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_redact_value(item) for item in value)
    return value


def redact_event(
    _logger: object, _method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """structlog processor that redacts every nested string value."""
    for key, value in list(event_dict.items()):
        event_dict[key] = _redact_value(value)
    return event_dict


def bind_call(call_id: str | None) -> None:
    """Bind the current call id to every subsequent log event (contextvars)."""
    if call_id is None:
        structlog.contextvars.unbind_contextvars("call_id")
    else:
        structlog.contextvars.bind_contextvars(call_id=call_id)


def clear_call() -> None:
    """Remove the call id bound with :func:`bind_call`."""
    structlog.contextvars.unbind_contextvars("call_id")


def configure_logging(settings: Settings, *, stream: TextIO | None = None) -> None:
    """Configure stdlib logging and structlog once per process."""
    target = stream if stream is not None else sys.stderr
    level = getattr(logging, settings.log_level, logging.INFO)
    logging.basicConfig(level=level, stream=target, format="%(message)s", force=True)

    processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        redact_event,
    ]
    as_json = settings.log_format == "json" or (
        settings.log_format == "auto" and not target.isatty()
    )
    if as_json:
        processors.append(structlog.processors.JSONRenderer(ensure_ascii=False))
    else:
        processors.append(structlog.dev.ConsoleRenderer(colors=False))

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(level),
        logger_factory=structlog.PrintLoggerFactory(file=target),
        cache_logger_on_first_use=False,
    )
