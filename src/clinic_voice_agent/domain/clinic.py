"""Authoritative clinic facts from CLINIC.md section 1.

Everything here is fictional and synthetic. Other modules must read these
constants instead of duplicating prices, hours or policy sentences.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import time
from types import MappingProxyType

CLINIC_NAME = "Clínica Dental Ceibo"
SHORT_NAME = "Ceibo Dental"
CITY = "Guayaquil"
COUNTRY = "Ecuador"
TIMEZONE_NAME = "America/Guayaquil"
CURRENCY = "USD"

CLINIC_WHATSAPP = "+593 99 000 0100"
CLINIC_PHONE = "(04) 000-0100"
CLINIC_EMAIL = "citas@ceibo-dental.example"
CLINIC_WEBSITE = "https://ceibo-dental.example"
EMERGENCY_PHONE = "+593 99 000 0911"
INTERNAL_ESCALATION_PHONE = "+593 99 000 0777"

SYNTHETIC_FOOTER = "Clínica ficticia con datos sintéticos — demostración de portafolio."

POLICY_TEXTS: dict[str, str] = {
    "cancellation": (
        "Puede cancelar o reprogramar sin costo hasta 24 horas antes de su cita. "
        "Con menos de 24 horas, la cancelación requiere la aprobación de recepción."
    ),
    "lateness": "Si llega más de 15 minutos tarde, su cita podría reprogramarse.",
    "minors": "Los pacientes menores de 18 años deben asistir con su representante legal.",
    "payment": (
        "Aceptamos efectivo, tarjetas de débito y crédito, y transferencia. "
        "Los precios incluyen IVA cuando aplica."
    ),
    "insurance": (
        "Trabajamos con Seguros Andinos Demo y Salud Pacífico Demo mediante reembolso; "
        "entregamos la factura y el informe para su trámite."
    ),
    "privacy": (
        "Sus datos se tratan conforme a la Ley Orgánica de Protección de Datos Personales "
        "del Ecuador (LOPDP). Puede solicitar acceso, rectificación o eliminación "
        "escribiendo a privacidad@ceibo-dental.example."
    ),
    "medical_advice": (
        "No podemos dar diagnósticos ni indicaciones médicas por este canal. "
        "Le recomendamos agendar una valoración con nuestros especialistas."
    ),
    "emergency": (
        "Si tiene sangrado abundante, hinchazón con fiebre o un golpe fuerte en los dientes, "
        "llame de inmediato a nuestra línea de emergencias +593 99 000 0911."
    ),
}


@dataclass(frozen=True, slots=True)
class Branch:
    """A clinic branch."""

    code: str
    name: str
    address: str


@dataclass(frozen=True, slots=True)
class OpeningHours:
    """Opening window of a weekday."""

    start: time
    end: time


@dataclass(frozen=True, slots=True)
class Practitioner:
    """A fictional practitioner with their per-branch working days.

    ``schedule`` maps a branch code to ISO weekday numbers (Monday = 0).
    """

    id: str
    name: str
    title: str
    specialty: str
    schedule: Mapping[str, tuple[int, ...]]


@dataclass(frozen=True, slots=True)
class Service:
    """A billable service with its duration, price and business constraints."""

    code: str
    name: str
    duration_min: int
    price_cents: int
    practitioner_ids: tuple[str, ...]
    notes: str = ""
    min_age: int | None = None
    max_age: int | None = None
    requires_prior: bool = False


BRANCHES: dict[str, Branch] = {
    "URD": Branch(
        code="URD",
        name="Urdesa",
        address="Av. Ficticia 101 y Calle Demo, Urdesa Central",
    ),
    "SAM": Branch(
        code="SAM",
        name="Samborondón",
        address="Km 1.5 Vía Ficticia, Plaza Demo, local 4",
    ),
}

# Both branches share the same hours: Mon-Fri 08:00-19:00, Sat 08:00-13:00.
OPENING_HOURS: dict[int, OpeningHours] = {
    0: OpeningHours(time(8, 0), time(19, 0)),
    1: OpeningHours(time(8, 0), time(19, 0)),
    2: OpeningHours(time(8, 0), time(19, 0)),
    3: OpeningHours(time(8, 0), time(19, 0)),
    4: OpeningHours(time(8, 0), time(19, 0)),
    5: OpeningHours(time(8, 0), time(13, 0)),
}

_PRACTITIONERS = (
    Practitioner(
        id="D01",
        name="Valeria Mendoza",
        title="Dra.",
        specialty="Odontología general",
        schedule=MappingProxyType({"URD": (0, 1, 2, 3, 4)}),
    ),
    Practitioner(
        id="D02",
        name="Andrés Salazar",
        title="Dr.",
        specialty="Endodoncia",
        # CLINIC.md gives branches and days separately; the resolved split is
        # Monday + Friday at URD and Wednesday at SAM.
        schedule=MappingProxyType({"URD": (0, 4), "SAM": (2,)}),
    ),
    Practitioner(
        id="D03",
        name="Camila Rivas",
        title="Dra.",
        specialty="Ortodoncia",
        schedule=MappingProxyType({"SAM": (1, 3, 5)}),
    ),
    Practitioner(
        id="D04",
        name="Mateo Cevallos",
        title="Dr.",
        specialty="Odontopediatría",
        schedule=MappingProxyType({"URD": (1, 3, 5)}),
    ),
    Practitioner(
        id="D05",
        name="Lucía Paredes",
        title="Dra.",
        specialty="Periodoncia e implantes",
        schedule=MappingProxyType({"SAM": (0, 1, 2, 3, 4)}),
    ),
)

_SERVICES = (
    Service(
        code="CON",
        name="Consulta de valoración",
        duration_min=30,
        price_cents=2500,
        practitioner_ids=("D01", "D04"),
        notes="Primera visita; incluye examen básico.",
    ),
    Service(
        code="LIM",
        name="Limpieza dental (profilaxis)",
        duration_min=45,
        price_cents=4000,
        practitioner_ids=("D01", "D05"),
    ),
    Service(
        code="RES",
        name="Restauración con resina (por pieza)",
        duration_min=60,
        price_cents=5500,
        practitioner_ids=("D01",),
    ),
    Service(
        code="END",
        name="Endodoncia unirradicular",
        duration_min=90,
        price_cents=18000,
        practitioner_ids=("D02",),
        notes="Requiere consulta previa (CON) o referencia.",
        requires_prior=True,
    ),
    Service(
        code="ENM",
        name="Endodoncia multirradicular",
        duration_min=120,
        price_cents=28000,
        practitioner_ids=("D02",),
        notes="Requiere consulta previa (CON) o referencia.",
        requires_prior=True,
    ),
    Service(
        code="EXT",
        name="Extracción simple",
        duration_min=45,
        price_cents=6000,
        practitioner_ids=("D01", "D05"),
    ),
    Service(
        code="BLA",
        name="Blanqueamiento en consultorio",
        duration_min=90,
        price_cents=22000,
        practitioner_ids=("D01",),
        notes="No para menores de 16 años.",
        min_age=16,
    ),
    Service(
        code="ORV",
        name="Valoración de ortodoncia",
        duration_min=45,
        price_cents=3500,
        practitioner_ids=("D03",),
    ),
    Service(
        code="ORC",
        name="Control de ortodoncia",
        duration_min=30,
        price_cents=4500,
        practitioner_ids=("D03",),
        notes="Solo pacientes con ortodoncia iniciada.",
        requires_prior=True,
    ),
    Service(
        code="PED",
        name="Consulta odontopediátrica",
        duration_min=30,
        price_cents=3000,
        practitioner_ids=("D04",),
        notes="Menores de 14 años; requiere representante legal.",
        max_age=13,
    ),
    Service(
        code="PER",
        name="Tratamiento periodontal (por cuadrante)",
        duration_min=60,
        price_cents=9000,
        practitioner_ids=("D05",),
    ),
    Service(
        code="IMV",
        name="Valoración de implante",
        duration_min=45,
        price_cents=4000,
        practitioner_ids=("D05",),
    ),
)

PRACTITIONERS: dict[str, Practitioner] = {item.id: item for item in _PRACTITIONERS}
SERVICES: dict[str, Service] = {item.code: item for item in _SERVICES}

_MIN_TOKEN_LENGTH = 3
_STOPWORDS = frozenset(
    {"de", "del", "la", "el", "los", "las", "con", "por", "para", "en", "y", "un", "una"}
)


def practitioner_by_id(practitioner_id: str) -> Practitioner:
    """Return a practitioner by id, raising ``KeyError`` when unknown."""
    return PRACTITIONERS[practitioner_id]


def service_by_code(code: str) -> Service:
    """Return a service by code, raising ``KeyError`` when unknown."""
    return SERVICES[code]


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return decomposed.encode("ascii", "ignore").decode("ascii").lower()


def _tokens(text: str) -> set[str]:
    return {token for token in re.findall(r"[a-z0-9]+", _fold(text)) if token}


def resolve_service(text: str) -> Service | list[Service] | None:
    """Resolve free text to one service, a candidate list, or ``None``.

    Matching is accent- and case-insensitive over service names and exact
    codes. When more than one service matches, all candidates are returned in
    code order so the caller (the agent) can ask a disambiguating question.
    """
    folded = _fold(text).strip()
    if not folded:
        return None
    code = folded.upper()
    if code in SERVICES:
        return SERVICES[code]
    query_tokens = {
        token
        for token in _tokens(text)
        if len(token) >= _MIN_TOKEN_LENGTH and token not in _STOPWORDS
    }
    if not query_tokens:
        return None
    matches = [service for service in SERVICES.values() if query_tokens <= _tokens(service.name)]
    if not matches:
        return None
    if len(matches) == 1:
        return matches[0]
    return sorted(matches, key=lambda service: service.code)
