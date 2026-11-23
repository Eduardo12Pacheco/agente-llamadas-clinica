"""Deterministic Spanish read-back builder for write operations (S7, T7).

The strings live in ``locale/es_ec.py``; this module only resolves the domain
data and verbalizes every number, date and time before the caller confirms.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, time
from decimal import Decimal
from typing import Any

from clinic_voice_agent.domain.clinic import POLICY_TEXTS, PRACTITIONERS, SERVICES, Service
from clinic_voice_agent.domain.clock import TZ
from clinic_voice_agent.domain.speech.datetime_es import date_to_words, time_to_words
from clinic_voice_agent.domain.speech.numbers import (
    cedula_to_words,
    money_to_words,
    phone_to_words,
)
from clinic_voice_agent.locale import es_ec

APPROVAL_THRESHOLD_HOURS = 24


def _title_words(title: str) -> str:
    return {"Dra.": "la doctora", "Dr.": "el doctor"}.get(title, title)


def _find_service(code: str, services: Mapping[str, Service]) -> Service | None:
    return services.get(code.upper()) or services.get(code)


def _parse_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return None


def _spoken_parts(value: Any, now: datetime) -> tuple[str, str]:
    moment = _parse_datetime(value)
    if moment is None:
        return str(value), ""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=TZ)
    clock: time = moment.timetz().replace(tzinfo=None)
    return date_to_words(moment.date(), now.date()), time_to_words(clock)


def _spoken_moment(value: Any, now: datetime) -> str:
    date_words, time_words = _spoken_parts(value, now)
    if not time_words:
        return date_words
    return f"{date_words} a {time_words}"


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:] if text else text


def build_readback(  # noqa: PLR0913 - documented optional context keywords
    tool: str,
    args: Mapping[str, Any],
    services: Mapping[str, Service] | None = None,
    now: datetime | None = None,
    *,
    appointment_start: Any = None,
    service_code: str | None = None,
    old_start: Any = None,
    new_start: Any = None,
) -> str:
    """Return the exact sentence the caller must confirm before a write."""
    reference = now or datetime.now(TZ)
    catalogue = services or SERVICES
    if old_start is None:
        old_start = args.get("old_start")
    if new_start is None:
        new_start = args.get("new_start") or args.get("start_at")

    if tool == "book_appointment":
        code = str(args.get("service", ""))
        service = _find_service(code, catalogue)
        service_name = _lower_first(service.name) if service else code
        practitioner = PRACTITIONERS.get(str(args.get("practitioner_id", "")))
        practitioner_label = (
            f"{_title_words(practitioner.title)} {practitioner.name}"
            if practitioner is not None
            else str(args.get("practitioner_id", ""))
        )
        branch = str(args.get("branch", ""))
        branch_name = {"URD": "Urdesa", "SAM": "Samborondón"}.get(branch, branch)
        price = (
            money_to_words(Decimal(service.price_cents) / Decimal(100))
            if service is not None
            else "precio confirmado"
        )
        spoken_date, spoken_time = _spoken_parts(args.get("start_at"), reference)
        return es_ec.READBACK_BOOK.format(
            service=service_name,
            practitioner=practitioner_label,
            branch=branch_name,
            date=spoken_date,
            time=spoken_time,
            money=price,
            suffix=es_ec.CONFIRMATION_SUFFIX,
        )

    if tool == "reschedule_appointment":
        return es_ec.READBACK_RESCHEDULE.format(
            old=_spoken_moment(old_start or args.get("appointment_id"), reference),
            new=_spoken_moment(new_start, reference),
            suffix=es_ec.CONFIRMATION_SUFFIX,
        )

    if tool == "cancel_appointment":
        code = str(service_code or args.get("service", ""))
        service = _find_service(code, catalogue)
        service_name = _lower_first(service.name) if service else "su cita"
        start = appointment_start or args.get("start_at")
        readback = es_ec.READBACK_CANCEL.format(
            service=service_name,
            date=_spoken_moment(start, reference),
            time=_spoken_moment(start, reference),
            suffix=es_ec.CONFIRMATION_SUFFIX,
        )
        moment = _parse_datetime(start)
        if moment is not None:
            if moment.tzinfo is None:
                moment = moment.replace(tzinfo=TZ)
            hours = (moment - reference).total_seconds() / 3600
            if hours < APPROVAL_THRESHOLD_HOURS:
                return es_ec.READBACK_CANCEL_LATE.format(
                    readback=readback, policy=POLICY_TEXTS["cancellation"]
                )
        return readback

    if tool == "register_patient":
        return es_ec.READBACK_REGISTER.format(
            name=str(args.get("full_name", "")),
            cedula=cedula_to_words(str(args.get("cedula", ""))),
            phone=phone_to_words(str(args.get("phone", ""))),
            suffix=es_ec.CONFIRMATION_SUFFIX,
        )

    return f"Ejecutar {tool} con los datos confirmados. {es_ec.CONFIRMATION_SUFFIX}"


__all__ = ["build_readback"]
