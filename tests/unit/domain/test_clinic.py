"""Tests for the clinic facts of CLINIC.md section 1."""

from __future__ import annotations

import pytest

from clinic_voice_agent.domain.clinic import (
    BRANCHES,
    CLINIC_EMAIL,
    CLINIC_NAME,
    CLINIC_PHONE,
    CLINIC_WEBSITE,
    CLINIC_WHATSAPP,
    EMERGENCY_PHONE,
    OPENING_HOURS,
    POLICY_TEXTS,
    PRACTITIONERS,
    SERVICES,
    SHORT_NAME,
    SYNTHETIC_FOOTER,
    Branch,
    Service,
    practitioner_by_id,
    resolve_service,
    service_by_code,
)

EXPECTED_POLICIES = {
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


def test_identity_and_contacts() -> None:
    assert CLINIC_NAME == "Clínica Dental Ceibo"
    assert SHORT_NAME == "Ceibo Dental"
    assert CLINIC_WHATSAPP == "+593 99 000 0100"
    assert CLINIC_PHONE == "(04) 000-0100"
    assert CLINIC_EMAIL == "citas@ceibo-dental.example"
    assert CLINIC_WEBSITE == "https://ceibo-dental.example"
    assert EMERGENCY_PHONE == "+593 99 000 0911"
    assert SYNTHETIC_FOOTER == (
        "Clínica ficticia con datos sintéticos — demostración de portafolio."
    )


def test_branches_have_the_fictional_addresses() -> None:
    assert set(BRANCHES) == {"URD", "SAM"}
    assert BRANCHES["URD"] == Branch(
        code="URD", name="Urdesa", address="Av. Ficticia 101 y Calle Demo, Urdesa Central"
    )
    assert BRANCHES["SAM"] == Branch(
        code="SAM", name="Samborondón", address="Km 1.5 Vía Ficticia, Plaza Demo, local 4"
    )


def test_opening_hours() -> None:
    assert OPENING_HOURS[0].start.hour == 8
    assert OPENING_HOURS[4].end.hour == 19
    assert OPENING_HOURS[5].start.hour == 8
    assert OPENING_HOURS[5].end.hour == 13
    assert 6 not in OPENING_HOURS


def test_policy_sentences_are_byte_for_byte() -> None:
    assert set(POLICY_TEXTS) == set(EXPECTED_POLICIES)
    for key, sentence in EXPECTED_POLICIES.items():
        assert POLICY_TEXTS[key] == sentence


def test_five_practitioners_with_branch_schedules() -> None:
    assert set(PRACTITIONERS) == {"D01", "D02", "D03", "D04", "D05"}
    d01 = practitioner_by_id("D01")
    assert (d01.name, d01.title, d01.specialty) == (
        "Valeria Mendoza",
        "Dra.",
        "Odontología general",
    )
    assert d01.schedule == {"URD": (0, 1, 2, 3, 4)}

    d02 = practitioner_by_id("D02")
    assert d02.title == "Dr."
    assert d02.specialty == "Endodoncia"
    # Decision: CLINIC.md gives branches and days separately; D02 works
    # Monday + Friday at URD and Wednesday at SAM.
    assert d02.schedule == {"URD": (0, 4), "SAM": (2,)}

    assert practitioner_by_id("D03").schedule == {"SAM": (1, 3, 5)}
    assert practitioner_by_id("D04").schedule == {"URD": (1, 3, 5)}
    assert practitioner_by_id("D05").schedule == {"SAM": (0, 1, 2, 3, 4)}


def test_twelve_services_with_exact_prices() -> None:
    assert len(SERVICES) == 12
    expected = {
        "CON": ("Consulta de valoración", 30, 2500),
        "LIM": ("Limpieza dental (profilaxis)", 45, 4000),
        "RES": ("Restauración con resina (por pieza)", 60, 5500),
        "END": ("Endodoncia unirradicular", 90, 18000),
        "ENM": ("Endodoncia multirradicular", 120, 28000),
        "EXT": ("Extracción simple", 45, 6000),
        "BLA": ("Blanqueamiento en consultorio", 90, 22000),
        "ORV": ("Valoración de ortodoncia", 45, 3500),
        "ORC": ("Control de ortodoncia", 30, 4500),
        "PED": ("Consulta odontopediátrica", 30, 3000),
        "PER": ("Tratamiento periodontal (por cuadrante)", 60, 9000),
        "IMV": ("Valoración de implante", 45, 4000),
    }
    for code, (name, duration, price_cents) in expected.items():
        service = service_by_code(code)
        assert service.name == name
        assert service.duration_min == duration
        assert service.price_cents == price_cents


def test_service_constraints() -> None:
    assert service_by_code("END").requires_prior is True
    assert service_by_code("ENM").requires_prior is True
    assert service_by_code("BLA").min_age == 16
    assert service_by_code("PED").max_age == 13
    assert service_by_code("CON").practitioner_ids == ("D01", "D04")
    assert isinstance(service_by_code("LIM"), Service)


def test_unknown_lookup_raises() -> None:
    with pytest.raises(KeyError):
        practitioner_by_id("D99")
    with pytest.raises(KeyError):
        service_by_code("XXX")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("LIM", "LIM"),
        ("lim", "LIM"),
        ("Limpieza", "LIM"),
        ("limpieza dental", "LIM"),
        ("  LIMPIEZA  ", "LIM"),
        ("blanqueamiento", "BLA"),
        ("endodoncia", "list:END,ENM"),
        ("restauración con resina", "RES"),
        ("consulta", "list:CON,PED"),
        ("valoración", "list:CON,IMV,ORV"),
        ("implante", "IMV"),
        ("ortodoncia", "list:ORC,ORV"),
        ("limpieza de oficina", None),
        ("de la", None),
        ("", None),
    ],
)
def test_resolve_service(text: str, expected: str | None) -> None:
    result = resolve_service(text)
    if expected is None:
        assert result is None
    elif expected.startswith("list:"):
        assert isinstance(result, list)
        assert [service.code for service in result] == expected[5:].split(",")
    else:
        assert isinstance(result, Service)
        assert result.code == expected


def test_resolve_service_ignores_accents_and_case() -> None:
    assert resolve_service("EXTRACCION").code == "EXT"  # type: ignore[union-attr]
    assert resolve_service("Restauración").code == "RES"  # type: ignore[union-attr]


def test_opening_hours_per_weekday() -> None:
    for weekday in range(5):
        assert OPENING_HOURS[weekday].start.hour == 8
        assert OPENING_HOURS[weekday].end.hour == 19
    assert OPENING_HOURS[5].end.hour == 13
    assert 6 not in OPENING_HOURS
