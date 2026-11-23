"""Knowledge-base documents must follow CLINIC.md facts and policy sentences."""

from __future__ import annotations

import re
from importlib.resources import files
from importlib.resources.abc import Traversable

import yaml

PUBLIC_DOCS = {
    "horarios-y-sedes",
    "servicios-y-precios",
    "politica-cancelacion",
    "primera-visita",
    "preparacion-endodoncia",
    "cuidados-post-extraccion",
    "blanqueamiento-faq",
    "ortodoncia-faq",
    "odontopediatria",
    "seguros-y-pagos",
    "privacidad-lopdp",
    "emergencias",
    "especialistas",
    "preguntas-frecuentes",
    "como-llegar",
}

REQUIRED_FRONT_MATTER = {"id", "title", "version", "updated", "classification"}

FRONT_MATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)

# Literal sentences from CLINIC.md section 1; these are the public contract.
POLICY_SENTENCES: dict[str, list[str]] = {
    "politica-cancelacion": [
        "Puede cancelar o reprogramar sin costo hasta 24 horas antes de su cita. Con menos de "
        "24 horas, la cancelación requiere la aprobación de recepción.",
        "Si llega más de 15 minutos tarde, su cita podría reprogramarse.",
    ],
    "odontopediatria": [
        "Los pacientes menores de 18 años deben asistir con su representante legal.",
    ],
    "servicios-y-precios": [
        "Aceptamos efectivo, tarjetas de débito y crédito, y transferencia. Los precios incluyen "
        "IVA cuando aplica.",
    ],
    "seguros-y-pagos": [
        "Trabajamos con Seguros Andinos Demo y Salud Pacífico Demo mediante reembolso; "
        "entregamos la factura y el informe para su trámite.",
    ],
    "privacidad-lopdp": [
        "Sus datos se tratan conforme a la Ley Orgánica de Protección de Datos Personales del "
        "Ecuador (LOPDP). Puede solicitar acceso, rectificación o eliminación escribiendo a "
        "privacidad@ceibo-dental.example.",
    ],
    "emergencias": [
        "No podemos dar diagnósticos ni indicaciones médicas por este canal. Le recomendamos "
        "agendar una valoración con nuestros especialistas.",
        "Si tiene sangrado abundante, hinchazón con fiebre o un golpe fuerte en los dientes, "
        "llame de inmediato a nuestra línea de emergencias +593 99 000 0911.",
    ],
}

INTERNAL_PHONE = "+593 99 000 0777"


def _read_docs(directory: Traversable) -> dict[str, str]:
    docs: dict[str, str] = {}
    for entry in directory.iterdir():
        if entry.name.endswith(".md"):
            docs[entry.name] = entry.read_text(encoding="utf-8")
    return docs


def _front_matter(text: str) -> dict[str, object]:
    match = FRONT_MATTER_RE.match(text)
    assert match is not None, "document is missing YAML front-matter"
    data = yaml.safe_load(match.group(1))
    assert isinstance(data, dict)
    return data


def _stem(filename: str) -> str:
    return filename.removesuffix(".md")


def test_public_knowledge_base_has_the_fifteen_documents() -> None:
    docs = _read_docs(files("clinic_voice_agent") / "resources" / "kb")
    assert {_stem(name) for name in docs} == PUBLIC_DOCS
    assert len(docs) == 15


def test_public_documents_have_valid_front_matter() -> None:
    docs = _read_docs(files("clinic_voice_agent") / "resources" / "kb")
    for filename, text in docs.items():
        data = _front_matter(text)
        assert data.keys() >= REQUIRED_FRONT_MATTER, filename
        assert data["id"] == _stem(filename)
        assert isinstance(data["title"], str)
        assert data["title"]
        assert int(str(data["version"])) >= 1
        assert str(data["updated"]) == "2026-11-22"
        assert data["classification"] == "public"


def test_internal_document_is_classified_internal() -> None:
    docs = _read_docs(files("clinic_voice_agent") / "resources" / "kb-internal")
    assert set(docs) == {"protocolo-recepcion.md"}
    data = _front_matter(docs["protocolo-recepcion.md"])
    assert data["classification"] == "internal"
    assert INTERNAL_PHONE in docs["protocolo-recepcion.md"]


def test_internal_phone_never_appears_in_public_documents() -> None:
    docs = _read_docs(files("clinic_voice_agent") / "resources" / "kb")
    for filename, text in docs.items():
        assert INTERNAL_PHONE not in text, filename


def test_policy_sentences_are_quoted_verbatim_in_their_documents() -> None:
    docs = _read_docs(files("clinic_voice_agent") / "resources" / "kb")
    for stem, sentences in POLICY_SENTENCES.items():
        text = docs[f"{stem}.md"]
        for sentence in sentences:
            assert sentence in text, f"missing policy sentence in {stem}.md"


def test_faq_has_at_least_twenty_five_answered_questions() -> None:
    docs = _read_docs(files("clinic_voice_agent") / "resources" / "kb")
    text = docs["preguntas-frecuentes.md"]
    questions = re.findall(r"^### ¿.+?\?$", text, flags=re.MULTILINE)
    assert len(questions) >= 25
    blocks = re.split(r"^### ", text, flags=re.MULTILINE)[1:]
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        assert len(lines) >= 2, "each question needs an answer paragraph"


def test_public_documents_contain_no_ten_digit_sequence() -> None:
    docs = _read_docs(files("clinic_voice_agent") / "resources" / "kb")
    pattern = re.compile(r"(?<!\d)\d{10}(?!\d)")
    for filename, text in docs.items():
        assert pattern.search(text) is None, filename
