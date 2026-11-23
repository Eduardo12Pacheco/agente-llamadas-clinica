"""Availability search over the pure slot generator (T7, S36)."""

from __future__ import annotations

import base64
import json
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from clinic_voice_agent.application.ports import AppointmentRepository
from clinic_voice_agent.domain.clinic import (
    BRANCHES,
    PRACTITIONERS,
    SERVICES,
    Practitioner,
    Service,
    practitioner_by_id,
    resolve_service,
)
from clinic_voice_agent.domain.clock import TZ, Clock
from clinic_voice_agent.domain.schedule import Interval, Slot, generate_slots, load_holidays
from clinic_voice_agent.domain.speech.datetime_es import date_to_words, time_to_words
from clinic_voice_agent.locale import es_ec

DEFAULT_DAYS_AHEAD = 14
MORNING_END_HOUR = 12
EVENING_START_HOUR = 19


@dataclass(frozen=True, slots=True)
class SlotOut:
    """A bookable slot with its opaque id and fully spoken description."""

    slot_id: str
    start: datetime
    end: datetime
    branch: str
    practitioner_id: str
    practitioner_name: str
    service_code: str
    spoken: str


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return decomposed.encode("ascii", "ignore").decode("ascii").lower().strip()


def _resolve_branch(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    folded = _fold(value)
    for code, branch in BRANCHES.items():
        if folded == _fold(code) or folded == _fold(branch.name):
            return code
    raise ValueError(f"unknown branch: {value!r}")


def _resolve_practitioner(value: str | None) -> Practitioner | None:
    if value is None or not value.strip():
        return None
    folded = _fold(value)
    for practitioner in PRACTITIONERS.values():
        if folded == _fold(practitioner.id):
            return practitioner
    matches = [
        practitioner
        for practitioner in PRACTITIONERS.values()
        if folded in _fold(practitioner.name)
    ]
    if len(matches) == 1:
        return matches[0]
    raise ValueError(f"unknown or ambiguous practitioner: {value!r}")


def _resolve_service(value: str) -> Service:
    resolved = resolve_service(value)
    if isinstance(resolved, Service):
        return resolved
    if isinstance(resolved, list) and resolved:
        return resolved[0]
    raise ValueError(f"unknown service: {value!r}")


def _parse_date(value: date | str | None, default: date) -> date:
    if value is None:
        return default
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value)
    raise ValueError(f"invalid date: {value!r}")


def _encode_slot_id(slot: Slot) -> str:
    payload = {
        "s": slot.service_code,
        "p": slot.practitioner_id,
        "b": slot.branch,
        "t": slot.start.isoformat(),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(encoded).decode().rstrip("=")


def parse_slot_id(slot_id: str) -> Slot:
    """Decode an opaque slot id back into a domain ``Slot``."""
    try:
        padding = "=" * (-len(slot_id) % 4)
        payload = json.loads(base64.urlsafe_b64decode(slot_id + padding))
        service = SERVICES[str(payload["s"])]
        practitioner = practitioner_by_id(str(payload["p"]))
        branch = str(payload["b"])
        start = datetime.fromisoformat(str(payload["t"]))
    except (KeyError, ValueError, TypeError, json.JSONDecodeError) as error:
        raise ValueError("invalid slot id") from error
    if branch not in BRANCHES or branch not in practitioner.schedule:
        raise ValueError("invalid slot id")
    return Slot(
        start=start,
        end=start + timedelta(minutes=service.duration_min),
        branch=branch,
        practitioner_id=practitioner.id,
        service_code=service.code,
    )


def _part_of_day(value: str | None) -> str | None:
    if value is None:
        return None
    folded = _fold(value)
    if folded in {"manana", "morning", "am"}:
        return "morning"
    if folded in {"tarde", "afternoon", "pm"}:
        return "afternoon"
    if folded in {"noche", "evening"}:
        return "evening"
    if folded in {"cualquiera", "any", "todo el dia"}:
        return None
    raise ValueError(f"unknown part of day: {value!r}")


def _matches_part_of_day(moment: datetime, wanted: str | None) -> bool:
    if wanted == "morning":
        return moment.hour < MORNING_END_HOUR
    if wanted == "afternoon":
        return MORNING_END_HOUR <= moment.hour < EVENING_START_HOUR
    if wanted == "evening":
        return moment.hour >= EVENING_START_HOUR
    return True


def _title_words(title: str) -> str:
    return {"Dra.": "la doctora", "Dr.": "el doctor"}.get(title, title)


def _spoken(slot: Slot, service: Service, practitioner: Practitioner, now: datetime) -> str:
    return es_ec.SLOT_SPOKEN.format(
        service=service.name,
        practitioner=f"{_title_words(practitioner.title)} {practitioner.name}",
        branch=BRANCHES[slot.branch].name,
        date=date_to_words(slot.start.date(), now.date()),
        time=time_to_words(slot.start.time()),
    )


class SchedulingService:
    """Resolve names and return the next free slots from the repository bookings."""

    def __init__(self, appointments: AppointmentRepository, clock: Clock) -> None:
        self._appointments = appointments
        self._clock = clock

    def find_slots(  # noqa: PLR0913 - documented keyword-only public API
        self,
        *,
        service: str,
        branch: str | None = None,
        date_from: date | str | None = None,
        date_to: date | str | None = None,
        practitioner: str | None = None,
        part_of_day: str | None = None,
        now: datetime | None = None,
        max_results: int = 4,
    ) -> list[SlotOut]:
        """Return up to ``max_results`` free slots, never colliding with bookings."""
        resolved_service = _resolve_service(service)
        resolved_branch = _resolve_branch(branch)
        resolved_practitioner = _resolve_practitioner(practitioner)
        wanted_part = _part_of_day(part_of_day)
        reference = now or self._clock.now()
        first_day = max(_parse_date(date_from, reference.date()), reference.date())
        last_day = _parse_date(date_to, first_day + timedelta(days=DEFAULT_DAYS_AHEAD))

        practitioner_ids: list[str]
        if resolved_practitioner is not None:
            if resolved_practitioner.id not in resolved_service.practitioner_ids:
                return []
            practitioner_ids = [resolved_practitioner.id]
        else:
            practitioner_ids = [
                claim for claim in resolved_service.practitioner_ids if claim in PRACTITIONERS
            ]

        holidays = load_holidays()
        candidates: list[Slot] = []
        for practitioner_id in practitioner_ids:
            practitioner_row = practitioner_by_id(practitioner_id)
            branches = (
                [resolved_branch]
                if resolved_branch is not None and resolved_branch in practitioner_row.schedule
                else ([] if resolved_branch is not None else list(practitioner_row.schedule))
            )
            for branch_code in branches:
                booked = [
                    Interval(start, end)
                    for start, end in self._appointments.booked_intervals(
                        practitioner_id,
                        datetime.combine(first_day, datetime.min.time(), tzinfo=reference.tzinfo),
                        datetime.combine(last_day, datetime.max.time(), tzinfo=reference.tzinfo),
                    )
                ]
                candidates.extend(
                    generate_slots(
                        now=reference,
                        service=resolved_service,
                        practitioner_id=practitioner_id,
                        branch=branch_code,
                        date_from=first_day,
                        date_to=last_day,
                        booked=booked,
                        holidays=holidays,
                    )
                )
        candidates = [slot for slot in candidates if _matches_part_of_day(slot.start, wanted_part)]
        candidates.sort(key=lambda slot: (slot.start, slot.practitioner_id, slot.branch))
        return [
            SlotOut(
                slot_id=_encode_slot_id(slot),
                start=slot.start,
                end=slot.end,
                branch=slot.branch,
                practitioner_id=slot.practitioner_id,
                practitioner_name=practitioner_by_id(slot.practitioner_id).name,
                service_code=slot.service_code,
                spoken=_spoken(
                    slot,
                    resolved_service,
                    practitioner_by_id(slot.practitioner_id),
                    reference.replace(tzinfo=reference.tzinfo or TZ),
                ),
            )
            for slot in candidates[:max_results]
        ]


def service_lookup() -> Mapping[str, Service]:
    """Return the immutable service catalogue for read-back helpers."""
    return SERVICES


__all__ = ["SchedulingService", "SlotOut", "parse_slot_id", "service_lookup"]
