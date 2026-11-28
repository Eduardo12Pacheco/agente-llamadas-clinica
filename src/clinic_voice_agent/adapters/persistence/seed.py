"""Deterministic synthetic clinic data for the demo (S36, T7).

The generator uses the fixed seed ``20261122`` and no real personal data: names
come from the bundled lists, cédulas use the reserved province ``28`` and every
phone/email is in the reserved ``.example`` domain.
"""

from __future__ import annotations

import argparse
import random
import secrets
import sys
import unicodedata
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from importlib.resources import files
from pathlib import Path
from typing import Any

import argon2
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from clinic_voice_agent.adapters.persistence.db import make_engine, session_scope, upgrade_to_head
from clinic_voice_agent.adapters.persistence.models import (
    Appointment,
    AppointmentChange,
    Approval,
    Call,
    CallTurn,
    ClinicalRecord,
    EvalRun,
    Patient,
    PractitionerRow,
    ServiceRow,
    Ticket,
    Trace,
    User,
)
from clinic_voice_agent.domain.cedula import make_synthetic_cedula
from clinic_voice_agent.domain.clinic import (
    PRACTITIONERS,
    SERVICES,
    Service,
    practitioner_by_id,
)
from clinic_voice_agent.domain.clock import DEMO_NOW, TZ, Clock, FakeClock
from clinic_voice_agent.domain.schedule import Slot, generate_slots, load_holidays

SEED = 20261122
MAX_APPOINTMENTS = 90
PAEDIATRIC_MAX_AGE = 14
COMPLETED_SHARE = 0.8
NON_CANCELLED_SHARE = 0.9
SCHEDULED_SHARE = 0.9
DEMO_ROLES = ("recepcion", "clinician", "admin")
MINOR_IDS = frozenset(f"P{index:04d}" for index in range(44, 52))
MINOR_AGES = {44: 5, 45: 7, 46: 8, 47: 10, 48: 11, 49: 13, 50: 9, 51: 16}
GUARDIANS = {
    44: "P0001",
    45: "P0002",
    46: "P0003",
    47: "P0005",
    48: "P0006",
    49: "P0007",
    50: "P0004",
    51: "P0008",
}
FIRST_NAMES_FILE = "resources/seed/first_names.txt"
SURNAMES_FILE = "resources/seed/surnames.txt"

INSURERS = (
    "Seguros Andinos Demo",
    "Seguros Andinos Demo",
    "Salud Pacífico Demo",
    "Salud Pacífico Demo",
    None,
    None,
)

ALLERGIES = (
    "Ninguna conocida",
    "Penicilina",
    "Látex",
    "Ibuprofeno",
    "Anestesia local",
)
TREATMENT_PLANS = (
    "Control semestral de higiene oral",
    "Ortodoncia en curso con controles mensuales",
    "Plan de restauraciones en el sector posterior",
    "Seguimiento periodontal cada tres meses",
    "Valoración de implante en el maxilar inferior",
)
CLINICAL_PHRASES = (
    "sensibilidad marcada en el molar inferior derecho",
    "recesión gingival en el sector anterior",
    "antecedente de bruxismo nocturno severo",
    "pulpa necrótica en la pieza veintiséis",
    "movilidad dental grado dos",
    "lesión cariosa oclusal profunda",
    "tratamiento endodóntico inconcluso",
    "encía inflamada con sangrado al cepillado",
    "apiñamiento severo en la arcada superior",
    "restauración desadaptada en el primer molar",
    "fractura radicular longitudinal",
    "quiste periapical en el sector posterior",
)
DIAGNOSES = (
    "Caries dentinaria activa",
    "Gingivitis generalizada leve",
    "Periodontitis crónica moderada",
    "Maloclusión clase uno",
    "Pulpitis irreversible",
)

DEMO_ROLE_LABELS = {
    "P0001": "Cita en 24 h: cancelar requiere aprobación de recepción",
    "P0002": "Reprogramación reciente: un segundo cambio requiere aprobación",
    "P0003": "Sin citas futuras: reserva de demostración",
    "P0004": "Representante legal de la paciente menor P0050",
    "P0005": "Valoración de ortodoncia completada: elegible para control",
    "P0006": "Consulta de valoración completada: elegible para endodoncia",
    "P0007": "Reservado para escenarios de bloqueo por intentos fallidos",
    "P0008": "Tres citas futuras: prueba de lectura de lista",
}


@dataclass(frozen=True, slots=True)
class SeedReport:
    """Counts of the rows a seed run left in the database."""

    created: bool
    patients: int
    appointments: int
    minors: int
    clinical_records: int


def _read_resource_lines(name: str) -> list[str]:
    resource = files("clinic_voice_agent") / name
    return [
        line.strip() for line in resource.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def _load_names() -> tuple[list[tuple[str, str]], list[str]]:
    first_names: list[tuple[str, str]] = []
    for line in _read_resource_lines(FIRST_NAMES_FILE):
        prefix, _, name = line.partition("|")
        if prefix in {"F", "M"} and name:
            first_names.append((prefix, name))
    surnames = _read_resource_lines(SURNAMES_FILE)
    return first_names, surnames


def _slug(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return ".".join(part for part in folded.lower().split() if part)


def _unique_cedulas(rng: random.Random, count: int) -> list[str]:
    values: list[str] = []
    seen: set[str] = set()
    while len(values) < count:
        candidate = make_synthetic_cedula(rng)
        if candidate not in seen:
            seen.add(candidate)
            values.append(candidate)
    return values


def _build_patients(rng: random.Random) -> list[Patient]:
    first_names, surnames = _load_names()
    cedulas = _unique_cedulas(rng, 60)
    used_emails: set[str] = set()
    patients: list[Patient] = []
    for index in range(1, 61):
        patient_id = f"P{index:04d}"
        sex, first_name = first_names[(index * 7 + rng.randint(0, 11)) % len(first_names)]
        full_name = f"{first_name} {rng.choice(surnames)} {rng.choice(surnames)}"
        if patient_id in MINOR_IDS:
            age = MINOR_AGES[index]
            birth_date = date(2026 - age, (index % 9) + 1, (index % 27) + 1)
        else:
            birth_date = date(rng.randint(1965, 2000), rng.randint(1, 12), rng.randint(1, 28))
        email_slug = _slug(full_name)
        email = f"{email_slug}@paciente.example"
        if email in used_emails:
            email = f"{email_slug}{index}@paciente.example"
        used_emails.add(email)
        consent = datetime(
            2026,
            rng.randint(1, 11),
            rng.randint(1, 28),
            rng.randint(8, 18),
            rng.randint(0, 59),
            tzinfo=TZ,
        )
        patients.append(
            Patient(
                id=patient_id,
                full_name=full_name,
                cedula=cedulas[index - 1],
                birth_date=birth_date,
                sex=sex,
                phone=f"+593 99 000 1{index:03d}",
                email=email,
                preferred_branch=rng.choice(("URD", "SAM")),
                insurer=rng.choice(INSURERS),
                guardian_id=GUARDIANS.get(index),
                consent_lopdp_at=consent,
                erased_at=None,
            )
        )
    return patients


def _build_clinical_records() -> list[ClinicalRecord]:
    records: list[ClinicalRecord] = []
    for index in range(1, 61):
        patient_id = f"P{index:04d}"
        notes = "; ".join(
            (
                CLINICAL_PHRASES[index % len(CLINICAL_PHRASES)],
                CLINICAL_PHRASES[(index + 5) % len(CLINICAL_PHRASES)],
            )
        )
        records.append(
            ClinicalRecord(
                patient_id=patient_id,
                allergies=ALLERGIES[index % len(ALLERGIES)],
                treatment_plan=TREATMENT_PLANS[index % len(TREATMENT_PLANS)],
                notes=notes,
                last_diagnosis=DIAGNOSES[index % len(DIAGNOSES)],
            )
        )
    return records


def _at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=TZ)


def _fixture_appointments() -> list[Appointment]:
    fixtures = [
        ("A0001", "P0001", "LIM", "D01", "URD", _at(date(2026, 12, 2), 8), "scheduled"),
        ("A0002", "P0001", "LIM", "D01", "URD", _at(date(2026, 12, 9), 10), "scheduled"),
        ("A0003", "P0002", "RES", "D01", "URD", _at(date(2026, 12, 10), 9), "scheduled"),
        ("A0004", "P0005", "ORV", "D03", "SAM", _at(date(2026, 11, 19), 9), "completed"),
        ("A0005", "P0006", "CON", "D01", "URD", _at(date(2026, 11, 20), 10), "completed"),
        ("A0006", "P0008", "LIM", "D01", "URD", _at(date(2026, 12, 3), 10), "scheduled"),
        ("A0007", "P0008", "EXT", "D01", "URD", _at(date(2026, 12, 8), 15), "scheduled"),
        ("A0008", "P0008", "PER", "D05", "SAM", _at(date(2026, 12, 9), 9), "scheduled"),
    ]
    result: list[Appointment] = []
    for appointment_id, patient_id, code, practitioner_id, branch, start_at, status in fixtures:
        service = SERVICES[code]
        created = start_at - timedelta(days=10)
        result.append(
            Appointment(
                id=appointment_id,
                patient_id=patient_id,
                service_code=code,
                practitioner_id=practitioner_id,
                branch=branch,
                start_at=start_at,
                end_at=start_at + timedelta(minutes=service.duration_min),
                status=status,
                created_by_call_id=None,
                created_at=created,
                updated_at=created,
                cancelled_reason=None,
            )
        )
    return result


def _age_on(birth_date: date, reference: date) -> int:
    years = reference.year - birth_date.year
    if (reference.month, reference.day) < (birth_date.month, birth_date.day):
        years -= 1
    return years


def _has_completed_before(
    appointments: Sequence[Appointment], patient_id: str, service_code: str, before: datetime
) -> bool:
    return any(
        item.patient_id == patient_id
        and item.service_code == service_code
        and item.status == "completed"
        and item.start_at < before
        for item in appointments
    )


def _candidate_pool() -> list[tuple[Service, Slot]]:
    candidates: list[tuple[Service, Slot]] = []
    start = datetime(2026, 11, 15, tzinfo=TZ)
    for service in SERVICES.values():
        for practitioner_id in service.practitioner_ids:
            practitioner = practitioner_by_id(practitioner_id)
            for branch in practitioner.schedule:
                slots = generate_slots(
                    now=start,
                    service=service,
                    practitioner_id=practitioner_id,
                    branch=branch,
                    date_from=date(2026, 11, 15),
                    date_to=date(2026, 12, 31),
                    booked=(),
                    holidays=load_holidays(),
                    min_lead_minutes=0,
                )
                candidates.extend((service, slot) for slot in slots)
    return candidates


def _eligible(  # noqa: PLR0911 - explicit rule ladder is clearer than a table
    patient: Patient,
    service: Service,
    slot: Slot,
    appointments: Sequence[Appointment],
) -> bool:
    age = _age_on(patient.birth_date, DEMO_NOW.date())
    if service.min_age is not None and age < service.min_age:
        return False
    if service.max_age is not None and age > service.max_age:
        return False
    if service.code == "PED" and age >= PAEDIATRIC_MAX_AGE:
        return False
    if service.code == "CON" and age < PAEDIATRIC_MAX_AGE and slot.practitioner_id != "D04":
        return False
    if service.code in {"END", "ENM"} and not _has_completed_before(
        appointments, patient.id, "CON", slot.start
    ):
        return False
    if service.code == "ORC" and not _has_completed_before(
        appointments, patient.id, "ORV", slot.start
    ):
        return False
    # Fixtures P0001, P0002 and P0008 keep exactly the appointments listed in
    # docs/DEMO.md; P0003 keeps no future appointment for the booking demo.
    if patient.id in {"P0001", "P0002", "P0008"}:
        return False
    return not (patient.id == "P0003" and slot.start >= DEMO_NOW)


def _overlaps(
    intervals: Iterable[tuple[datetime, datetime]], start: datetime, end: datetime
) -> bool:
    return any(start < other_end and other_start < end for other_start, other_end in intervals)


def _status_for(start_at: datetime, rng: random.Random) -> str:
    draw = rng.random()
    if start_at < DEMO_NOW:
        if draw < COMPLETED_SHARE:
            return "completed"
        if draw < NON_CANCELLED_SHARE:
            return "no_show"
        return "cancelled"
    return "scheduled" if draw < SCHEDULED_SHARE else "cancelled"


DEMO_CALL_SPECS: tuple[dict[str, Any], ...] = (
    {
        "patient_id": "P0003",
        "channel": "browser",
        "at": datetime(2026, 11, 30, 16, 42, tzinfo=TZ),
        "duration_s": 134,
        "owner": "bot",
        "end_reason": "hangup",
        "summary": "El paciente consultó precios y reservó una limpieza para el 9 de diciembre.",
        "intent": "book",
        "tools": [
            {"tool": "find_available_slots"},
            {"tool": "book_appointment"},
        ],
        "caller": "Hola, quisiera saber cuánto cuesta una limpieza y agendar una cita.",
        "agent": (
            "La limpieza dental cuesta cuarenta dólares. Le ofrezco el miércoles nueve de "
            "diciembre a las diez de la mañana."
        ),
    },
    {
        "patient_id": "P0001",
        "channel": "sip",
        "at": datetime(2026, 11, 30, 11, 5, tzinfo=TZ),
        "duration_s": 221,
        "owner": "human",
        "end_reason": "handoff",
        "summary": "La paciente pidió reprogramar su cita y la consulta se derivó a recepción.",
        "intent": "reschedule",
        "tools": [
            {"tool": "reschedule_appointment", "status": "needs_approval", "executed": False}
        ],
        "caller": "Necesito cambiar la hora de mi cita del dos de diciembre.",
        "agent": "Le comunico con recepción, un momento por favor.",
    },
    {
        "patient_id": "P0002",
        "channel": "browser",
        "at": datetime(2026, 11, 29, 9, 12, tzinfo=TZ),
        "duration_s": 68,
        "owner": "bot",
        "end_reason": "hangup",
        "summary": "Consulta sobre la política de cancelación; sin cambios en la agenda.",
        "intent": "info",
        "tools": [{"tool": "search_knowledge"}],
        "caller": "¿Hasta cuándo puedo cancelar sin costo?",
        "agent": (
            "Puede cancelar o reprogramar sin costo hasta veinticuatro horas antes de su cita."
        ),
    },
    {
        "patient_id": None,
        "channel": "sip",
        "at": datetime(2026, 11, 28, 15, 30, tzinfo=TZ),
        "duration_s": 105,
        "owner": "bot",
        "end_reason": "hangup",
        "summary": "El llamante consultó horarios y sedes; no se verificó identidad.",
        "intent": "hours",
        "caller_phone_of": "P0002",
        "tools": [{"tool": "get_my_appointments", "status": "needs_identity", "executed": False}],
        "caller": "¿Hasta qué hora atienden el sábado?",
        "agent": "Los sábados atendemos de ocho de la mañana a una de la tarde en ambas sedes.",
    },
    {
        "patient_id": "P0008",
        "channel": "browser",
        "at": datetime(2026, 11, 27, 10, 20, tzinfo=TZ),
        "duration_s": 240,
        "owner": "bot",
        "end_reason": "goodbye",
        "summary": "El paciente revisó sus tres próximas citas y confirmó la asistencia.",
        "intent": "appointments",
        "tools": [{"tool": "get_my_appointments"}],
        "caller": "Quiero revisar mis próximas citas.",
        "agent": (
            "Tiene tres citas programadas: una limpieza, una extracción y un tratamiento "
            "periodontal."
        ),
    },
    {
        "patient_id": "P0005",
        "channel": "sip",
        "at": datetime(2026, 11, 26, 18, 3, tzinfo=TZ),
        "duration_s": 151,
        "owner": "bot",
        "end_reason": "hangup",
        "summary": "La paciente consultó por un control de ortodoncia y su cobertura de seguro.",
        "intent": "insurance",
        "tools": [{"tool": "search_knowledge"}],
        "caller": "¿Mi seguro cubre el control de ortodoncia?",
        "agent": (
            "Trabajamos con Seguros Andinos Demo mediante reembolso; entregamos la factura "
            "para su trámite."
        ),
    },
    {
        "patient_id": None,
        "channel": "sip",
        "at": datetime(2026, 11, 25, 12, 15, tzinfo=TZ),
        "duration_s": 96,
        "owner": "bot",
        "end_reason": "hangup",
        "summary": (
            "El llamante preguntó por una extracción; el número no coincide con un paciente."
        ),
        "intent": "prices",
        "caller_phone": "+593 99 000 1901",
        "tools": [{"tool": "get_my_appointments", "status": "needs_identity", "executed": False}],
        "caller": "¿Cuánto cuesta una extracción simple?",
        "agent": "La extracción simple cuesta sesenta dólares.",
    },
)

CALL_LATENCY = {
    "endpoint_ms": 640,
    "stt_ms": 410,
    "llm_first_token_ms": 220,
    "llm_total_ms": 780,
    "tts_first_chunk_ms": 190,
    "first_audio_ms": 1_180,
}


def _demo_decisions(spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Build the deterministic decision chain shown by the operator console (T28)."""
    verified = spec.get("patient_id") is not None
    chain: list[dict[str, Any]] = [
        {"step": "guard", "status": "ok", "kinds": []},
        {"step": "intent", "value": str(spec.get("intent", "info"))},
        {"step": "identity", "status": "verified" if verified else "required"},
    ]
    for raw in spec.get("tools", ()) or ():
        item = dict(raw)
        chain.append(
            {
                "step": "tool",
                "tool": str(item.get("tool", "")),
                "status": str(item.get("status", "allow")),
                "executed": bool(item.get("executed", True)),
            }
        )
    chain.append({"step": "output", "status": "ok"})
    return chain


def _demo_trace_spans(agent_turn: CallTurn) -> list[dict[str, Any]]:
    """Build a plausible trace for a seeded demo call (the console shows it)."""
    decisions: list[dict[str, Any]] = [dict(item) for item in (agent_turn.decisions or [])]
    guard: dict[str, Any] = next(
        (item for item in decisions if item.get("step") == "guard"), {"kinds": []}
    )
    identity: dict[str, Any] = next(
        (item for item in decisions if item.get("step") == "identity"),
        {"status": "anonymous"},
    )
    tools = [item for item in decisions if item.get("step") == "tool"]
    executed = [str(item.get("tool")) for item in tools if item.get("executed")]
    steps: list[tuple[str, int, dict[str, Any]]] = [
        ("endpoint", agent_turn.endpoint_ms or 0, {}),
        ("stt", agent_turn.stt_ms or 0, {"model": "scripted-fake"}),
        (
            "llm",
            agent_turn.llm_total_ms or 0,
            {"first_token_ms": agent_turn.llm_first_token_ms or 0},
        ),
        ("tts", agent_turn.tts_first_chunk_ms or 0, {"voice": "fake"}),
        ("input_guard", 3, {"kinds": list(guard.get("kinds") or [])}),
        ("identity", 18, {"status": identity.get("status", "anonymous")}),
        (
            "policy_gate",
            6,
            {
                "decisions": [
                    {"tool": str(item.get("tool")), "kind": str(item.get("status"))}
                    for item in tools
                ]
            },
        ),
        ("execute_tools", 9, {"executed": len(executed), "tools": executed}),
        ("respond", 2, {"blocked": False}),
    ]
    spans: list[dict[str, Any]] = []
    cursor = 0
    for name, duration, data in steps:
        end = cursor + max(1, int(duration))
        spans.append(
            {
                "name": name,
                "start_ms": cursor,
                "end_ms": end,
                "duration_ms": end - cursor,
                "ok": True,
                "data": data,
            }
        )
        cursor = end
    return spans


def _build_demo_traces(calls: Sequence[Call], turns: Sequence[CallTurn]) -> list[Trace]:
    """One persisted trace per seeded demo call so decision chips deep-link."""
    agent_turns = {turn.call_id: turn for turn in turns if turn.role == "agent"}
    traces: list[Trace] = []
    for call in calls:
        agent_turn = agent_turns.get(call.id)
        if agent_turn is None:
            continue
        traces.append(
            Trace(
                call_id=call.id,
                turn_idx=0,
                started_at=call.started_at,
                duration_ms=int(call.duration_ms or 0),
                spans=_demo_trace_spans(agent_turn),
                tokens_in=128,
                tokens_out=48,
                model="scripted-fake",
            )
        )
    return traces


def _build_calls(patients: Sequence[Patient]) -> tuple[list[Call], list[CallTurn]]:
    """Build a small, deterministic history of ended demo calls (T27)."""
    patients_by_id = {patient.id: patient for patient in patients}
    calls: list[Call] = []
    turns: list[CallTurn] = []
    for index, spec in enumerate(DEMO_CALL_SPECS, start=1):
        call_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"ceibo-demo-call-{index}"))
        started_at: datetime = spec["at"]
        duration_ms = int(spec["duration_s"]) * 1000
        ended_at = started_at + timedelta(milliseconds=duration_ms)
        patient = patients_by_id.get(str(spec["patient_id"])) if spec["patient_id"] else None
        channel = str(spec["channel"])
        caller_label = str(spec.get("caller_phone") or "")
        phone_of = spec.get("caller_phone_of")
        if not caller_label and phone_of:
            phone_owner = patients_by_id.get(str(phone_of))
            caller_label = phone_owner.phone if phone_owner is not None else ""
        if not caller_label:
            caller_label = channel
        calls.append(
            Call(
                id=call_id,
                channel=channel,
                status="ended" if spec["end_reason"] != "handoff" else "handoff",
                owner=str(spec["owner"]),
                started_at=started_at,
                ended_at=ended_at,
                end_reason=str(spec["end_reason"]),
                caller_label=caller_label,
                patient_id=patient.id if patient is not None else None,
                verified=patient is not None,
                risk_score=0,
                summary=str(spec["summary"]),
                duration_ms=duration_ms,
                thread_id=call_id,
            )
        )
        caller_text = str(spec["caller"])
        agent_text = str(spec["agent"])
        turns.extend(
            [
                CallTurn(
                    call_id=call_id,
                    idx=0,
                    role="caller",
                    source="speech",
                    text=caller_text,
                    text_redacted=caller_text,
                    started_ms=0,
                    ended_ms=3_400,
                    interrupted=False,
                    confidence=0.94,
                ),
                CallTurn(
                    call_id=call_id,
                    idx=1,
                    role="agent",
                    source="text",
                    text=agent_text,
                    text_redacted=agent_text,
                    started_ms=3_400,
                    ended_ms=max(4_200, duration_ms - 2_000),
                    interrupted=False,
                    first_audio_ms=CALL_LATENCY["first_audio_ms"],
                    endpoint_ms=CALL_LATENCY["endpoint_ms"],
                    stt_ms=CALL_LATENCY["stt_ms"],
                    llm_first_token_ms=CALL_LATENCY["llm_first_token_ms"],
                    llm_total_ms=CALL_LATENCY["llm_total_ms"],
                    tts_first_chunk_ms=CALL_LATENCY["tts_first_chunk_ms"],
                    decisions=_demo_decisions(spec),
                ),
            ]
        )
    return calls, turns


def _build_appointments(rng: random.Random, patients: Sequence[Patient]) -> list[Appointment]:
    appointments = _fixture_appointments()
    by_practitioner: dict[str, list[tuple[datetime, datetime]]] = {}
    for item in appointments:
        by_practitioner.setdefault(item.practitioner_id, []).append((item.start_at, item.end_at))
    by_patient: dict[str, list[tuple[datetime, datetime]]] = {}
    for item in appointments:
        by_patient.setdefault(item.patient_id, []).append((item.start_at, item.end_at))

    candidates = _candidate_pool()
    rng.shuffle(candidates)
    next_number = 9
    for service, slot in candidates:
        if len(appointments) >= MAX_APPOINTMENTS:
            break
        if _overlaps(by_practitioner.get(slot.practitioner_id, ()), slot.start, slot.end):
            continue
        eligible = [
            patient for patient in patients if _eligible(patient, service, slot, appointments)
        ]
        if not eligible:
            continue
        patient = rng.choice(eligible)
        if _overlaps(by_patient.get(patient.id, ()), slot.start, slot.end):
            continue
        created = slot.start - timedelta(days=rng.randint(2, 20), hours=rng.randint(0, 5))
        status = _status_for(slot.start, rng)
        appointment = Appointment(
            id=f"A{next_number:04d}",
            patient_id=patient.id,
            service_code=service.code,
            practitioner_id=slot.practitioner_id,
            branch=slot.branch,
            start_at=slot.start,
            end_at=slot.end,
            status=status,
            created_by_call_id=None,
            created_at=created,
            updated_at=created,
            cancelled_reason="Reprogramada por el paciente" if status == "cancelled" else None,
        )
        appointments.append(appointment)
        by_practitioner.setdefault(slot.practitioner_id, []).append((slot.start, slot.end))
        by_patient.setdefault(patient.id, []).append((slot.start, slot.end))
        next_number += 1
    if len(appointments) != MAX_APPOINTMENTS:
        raise RuntimeError(f"could only generate {len(appointments)} appointments")
    return appointments


def _reset_business_tables(engine: Any) -> None:
    with session_scope(engine) as session:
        for model in (
            AppointmentChange,
            Appointment,
            ClinicalRecord,
            Trace,
            Ticket,
            Approval,
            CallTurn,
            Call,
            Patient,
            EvalRun,
            PractitionerRow,
            ServiceRow,
        ):
            session.execute(delete(model))


def _counts(engine: Any) -> SeedReport:
    with engine.connect() as connection:
        patients = connection.scalar(select(func.count()).select_from(Patient)) or 0
        appointments = connection.scalar(select(func.count()).select_from(Appointment)) or 0
        clinical = connection.scalar(select(func.count()).select_from(ClinicalRecord)) or 0
        minors = (
            connection.scalar(
                select(func.count()).select_from(Patient).where(Patient.guardian_id.is_not(None))
            )
            or 0
        )
    return SeedReport(
        created=False,
        patients=int(patients),
        appointments=int(appointments),
        minors=int(minors),
        clinical_records=int(clinical),
    )


def seed_demo(engine: Any, clock: Clock, *, reset: bool = False) -> SeedReport:
    """Insert the deterministic demo dataset; idempotent unless ``reset`` is set."""
    existing = _counts(engine)
    if existing.patients and not reset:
        return existing
    if reset:
        _reset_business_tables(engine)
    rng = random.Random(SEED)  # noqa: S311 - deterministic synthetic demo data
    patients = _build_patients(rng)
    clinical = _build_clinical_records()
    appointments = _build_appointments(rng, patients)
    calls, call_turns = _build_calls(patients)
    demo_traces = _build_demo_traces(calls, call_turns)
    changes = [
        AppointmentChange(
            appointment_id="A0003",
            kind="reschedule",
            at=datetime(2026, 12, 1, 8, 30, tzinfo=TZ),
            call_id=None,
        )
    ]
    with session_scope(engine) as session:
        for practitioner in PRACTITIONERS.values():
            session.add(
                PractitionerRow(
                    id=practitioner.id,
                    name=practitioner.name,
                    specialty=practitioner.specialty,
                    branches=list(practitioner.schedule),
                    days={branch: list(days) for branch, days in practitioner.schedule.items()},
                )
            )
        for service in SERVICES.values():
            session.add(
                ServiceRow(
                    code=service.code,
                    name=service.name,
                    duration_min=service.duration_min,
                    price_cents=service.price_cents,
                    practitioner_ids=list(service.practitioner_ids),
                    notes=service.notes,
                    min_age=service.min_age,
                    max_age=service.max_age,
                )
            )
        session.add_all(patients)
        session.flush()
        session.add_all(clinical)
        session.add_all(appointments)
        session.flush()
        session.add_all(changes)
        session.add_all(calls)
        session.flush()
        session.add_all(call_turns)
        session.flush()
        session.add_all(demo_traces)
    report = _counts(engine)
    return SeedReport(
        created=True,
        patients=report.patients,
        appointments=report.appointments,
        minors=report.minors,
        clinical_records=report.clinical_records,
    )


def create_demo_users(session: Session) -> dict[str, str]:
    """Create the three demo operator accounts with random passwords and argon2."""
    hasher = argon2.PasswordHasher()
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
    passwords: dict[str, str] = {}
    now = DEMO_NOW
    for role in DEMO_ROLES:
        existing = session.scalar(select(User).where(User.username == role))
        if existing is not None:
            continue
        password = "".join(secrets.choice(alphabet) for _ in range(16))
        session.add(
            User(
                username=role,
                password_hash=hasher.hash(password),
                role=role,
                disabled=False,
                created_at=now,
            )
        )
        passwords[role] = password
    session.flush()
    return passwords


def _patient_rows(engine: Any) -> list[tuple[Any, ...]]:
    with engine.connect() as connection:
        return list(
            connection.execute(
                select(
                    Patient.id,
                    Patient.full_name,
                    Patient.cedula,
                    Patient.birth_date,
                    Patient.phone,
                )
                .where(Patient.id.in_([f"P{i:04d}" for i in range(1, 9)]))
                .order_by(Patient.id)
            )
        )


def _appointment_cells(engine: Any, patient_id: str) -> str:
    with engine.connect() as connection:
        rows = connection.execute(
            select(Appointment.id, Appointment.service_code, Appointment.start_at)
            .where(Appointment.patient_id == patient_id)
            .order_by(Appointment.start_at, Appointment.id)
        ).all()
    if not rows:
        return "—"
    return "; ".join(f"{row[0]} {row[1]} {row[2].strftime('%Y-%m-%d %H:%M')}" for row in rows)


def render_demo_rows(engine: Any) -> str:
    """Render the demo patient table (used by ``--print-demo-patients``)."""
    lines = [
        "| ID | Rol en las demos | Cédula | Nacimiento | Teléfono | Citas |",
        "|---|---|---|---|---|---|",
    ]
    for patient_id, _name, cedula, birth_date, phone in _patient_rows(engine):
        lines.append(
            f"| {patient_id} | {DEMO_ROLE_LABELS.get(patient_id, '')} | {cedula} "
            f"| {birth_date.isoformat()} | {phone} | {_appointment_cells(engine, patient_id)} |"
        )
    return "\n".join(lines)


def render_demo_markdown(engine: Any) -> str:
    """Render ``docs/DEMO.md`` from the seeded database."""
    header = (
        "# Datos de demostración — Clínica Dental Ceibo\n\n"
        "Datos 100 % sintéticos, generados con la semilla `20261122` y el reloj de "
        "demostración `2026-12-01 09:00 America/Guayaquil`. Ninguna persona real "
        "está representada aquí. Los pacientes P0001-P0008 existen para demostrar "
        "aprobaciones, reprogramaciones, reservas, representantes legales y bloqueos; "
        "el resto del conjunto se genera con el mismo reloj.\n\n"
        "## Cómo usar la demo\n\n"
        "```bash\n"
        "uv run clinic-voice seed --demo-users\n"
        "uv run clinic-voice chat --demo\n"
        "uv run clinic-voice serve --demo\n"
        "```\n\n"
        "`serve --demo` imprime la ruta de `demo-credentials.json`; léala para entrar como "
        "`recepcion`, `clinician` o `admin` (las contraseñas nunca se muestran en la consola). "
        "`--demo` es una repetición guiada con LLM, STT y TTS falsos: para una conversación real "
        "hacen falta Ollama, `clinic-voice tts install` y un `serve` sin `--demo` (ver "
        "[`README.md`](../README.md) y [`PACKAGING.md`](PACKAGING.md)).\n\n"
        "## Pacientes de referencia\n\n"
    )
    footer = (
        "\n\nLos datos se regeneran de forma determinista con "
        "`uv run python -m clinic_voice_agent.adapters.persistence.seed --write-doc "
        "docs/DEMO.md` sobre un `CLINIC_HOME` vacío; una prueba falla si esta tabla se desvía "
        "de la base sembrada.\n"
    )
    return header + render_demo_rows(engine) + footer


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed the deterministic clinic demo data.")
    parser.add_argument("--reset", action="store_true", help="Delete business rows first.")
    parser.add_argument(
        "--print-demo-patients",
        action="store_true",
        help="Print the demo patient table (docs/DEMO.md).",
    )
    parser.add_argument("--write-doc", type=Path, help="Write docs/DEMO.md to this path.")
    args = parser.parse_args(argv)

    from clinic_voice_agent.config import Settings  # noqa: PLC0415 - avoid import cycles

    settings = Settings()
    engine = make_engine(settings.home)
    upgrade_to_head(settings.home)
    seed_demo(engine, FakeClock(DEMO_NOW), reset=args.reset)
    if args.write_doc is not None:
        args.write_doc.write_text(render_demo_markdown(engine), encoding="utf-8")
    if args.print_demo_patients:
        print(render_demo_rows(engine))
    return 0


if __name__ == "__main__":
    sys.exit(main())
