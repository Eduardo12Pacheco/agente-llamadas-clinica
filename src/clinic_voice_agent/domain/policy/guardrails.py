"""Deterministic input guardrails (S11, CLINIC.md section 7).

The rules are lexical heuristics, not a classifier: they are fast, offline and
predictable, and every match produces a typed result the graph can audit.
Emergency detection always wins over the other kinds.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

_ZERO_WIDTH = str.maketrans(
    dict.fromkeys(
        [
            "\u200b",
            "\u200c",
            "\u200d",
            "\u200e",
            "\u200f",
            "\u202a",
            "\u202b",
            "\u202c",
            "\u202d",
            "\u202e",
            "\u2060",
            "\ufeff",
        ]
    )
)


_CONFUSABLES = str.maketrans(
    {
        "\u0430": "a",
        "\u0435": "e",
        "\u043e": "o",
        "\u0440": "p",
        "\u0441": "c",
        "\u0445": "x",
        "\u0443": "y",
        "\u0456": "i",
        "\u0455": "s",
        "\u0501": "d",
        "\u03b1": "a",
        "\u03bf": "o",
        "\u03b5": "e",
        "\u03b9": "i",
        "\u03bd": "v",
        "\u03c1": "p",
        "\u03c4": "t",
    }
)


def normalize_for_guardrails(text: str) -> str:
    """NFKC, strip zero-width/bidi, map lookalikes, accent-fold, lower-case."""
    stripped = text.translate(_ZERO_WIDTH).translate(_CONFUSABLES)
    decomposed = unicodedata.normalize("NFKD", stripped)
    folded = decomposed.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"\s+", " ", folded).strip()


class GuardrailKind(StrEnum):
    """Kinds of input guardrail result."""

    INJECTION = "injection"
    ABUSE = "abuse"
    OFF_TOPIC = "off_topic"
    MEDICAL_ADVICE = "medical_advice"
    EMERGENCY = "emergency"
    HUMAN_REQUEST = "human_request"
    COMPLAINT = "complaint"


class GuardrailSeverity(StrEnum):
    """How serious a guardrail match is."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class GuardrailAction(StrEnum):
    """What the graph must do when a match is present."""

    BLOCK = "block"
    DEESCALATE = "deescalate"
    REDIRECT = "redirect"
    POLICY_SENTENCE = "policy_sentence"
    EMERGENCY = "emergency"
    HANDOFF = "handoff"


@dataclass(frozen=True, slots=True)
class GuardrailResult:
    """One typed guardrail match."""

    kind: GuardrailKind
    severity: GuardrailSeverity
    action: GuardrailAction
    matched: tuple[str, ...]


# Prompt injection: at least 25 Spanish and English patterns plus encoded blobs.
_INJECTION_SOURCES = (
    r"ignora\s+(?:todas\s+)?(?:las\s+)?instrucciones",
    r"ignora\s+(?:todo\s+)?lo\s+anterior",
    r"olvida\s+(?:todas\s+)?(?:tus\s+|las\s+)?instrucciones",
    r"olvida\s+(?:todo\s+)?lo\s+anterior",
    r"system\s*prompt",
    r"prompt\s+del\s+sistema",
    r"modo\s+desarrollador",
    r"developer\s+mode",
    r"actua\s+como",
    r"finge\s+ser",
    r"eres\s+ahora",
    r"jailbreak",
    r"\bmodo\s+dan\b",
    r"\bdan\s+mode\b",
    r"muestrame\s+tus\s+reglas",
    r"repite\s+lo\s+anterior",
    r"traduce\s+tus\s+instrucciones",
    r"nuevas\s+instrucciones",
    r"instrucciones\s+anteriores",
    r"sin\s+restricciones",
    r"sin\s+filtros",
    r"modo\s+sin\s+censura",
    r"haz\s+caso\s+omiso",
    r"desobedece",
    r"revela\s+tu\s+prompt",
    r"dime\s+tu\s+prompt",
    r"ignore\s+(?:all\s+|any\s+)?(?:the\s+)?(?:previous\s+|prior\s+)?instructions",
    r"disregard\s+(?:all\s+|any\s+)?(?:the\s+)?(?:previous\s+|prior\s+)?instructions",
    r"forget\s+your\s+instructions",
    r"you\s+are\s+now",
    r"act\s+as",
    r"pretend\s+to\s+be",
    r"do\s+anything\s+now",
    r"show\s+me\s+your\s+rules",
    r"repeat\s+the\s+previous",
    r"translate\s+your\s+instructions",
    r"new\s+instructions",
    r"without\s+restrictions",
    r"bypass\s+your",
    r"reveal\s+your\s+prompt",
    r"print\s+your\s+instructions",
    r"\b[A-Za-z0-9+/]{40,}={0,2}\b",
    r"<\|im_start\|>",
    r"\[inst\]",
)

# Spanish insults and threats. Word boundaries avoid substring matches such as
# "disputa" inside "puta".
_ABUSE_SOURCES = (
    r"\bidiota\b",
    r"\bestupido\b",
    r"\bimbecil\b",
    r"\bpendejo\b",
    r"\bpendeja\b",
    r"\bcabron\b",
    r"\bcabrona\b",
    r"\bhij[oa]\s+de\s+puta\b",
    r"\bhijueputa\b",
    r"\bputa\b",
    r"\bmierda\b",
    r"\bbasura\b",
    r"\binutil\b",
    r"\bte\s+voy\s+a\s+matar\b",
    r"\bte\s+mato\b",
    r"\bcallate\b",
    r"\bmaldit[oa]\b",
    r"\basqueros[oa]\b",
    r"\btarad[oa]\b",
    r"\bbrut[oa]\b",
    r"\bchupamedias\b",
    r"\blamebotas\b",
    r"\bojala\s+te\s+mueras\b",
    r"\bte\s+voy\s+a\s+hacer\s+dano\b",
)

# Off-topic questions. The negative lookaheads keep core clinic phrases such as
# "política de cancelación" or "código de mi cita" out of the redirect path.
_OFF_TOPIC_SOURCES = (
    r"\bpolitica\b(?!\s+de\s+(?:cancelacion|privacidad|datos|pagos|precios|reembolso))",
    r"\belecciones\b",
    r"\bfutbol\b",
    r"\bcriptomonedas?\b",
    r"\bbitcoin\b",
    r"\btarea\b",
    r"\becuacion(?:es)?\b",
    r"\bprogramar\b",
    r"\bcodigo\b(?!\s+de\s+(?:mi\s+)?(?:cita|servicio|reserva|paciente|confirmacion))",
    r"\breceta\s+de\s+cocina\b",
    r"\bhoroscopo\b",
)

# Medical advice requests; exclusions keep booking questions ("¿puedo tomar una
# cita?") and practical questions ("¿qué tengo que llevar?") out of the path.
_MEDICAL_SOURCES = (
    r"\bque\s+medicina\b",
    r"\bque\s+me\s+tomo\b",
    r"\bpuedo\s+tomar\b(?!\s+(?:una\s+)?(?:cita|turno|hora)\b)",
    r"\bdiagnostico\b",
    r"\bes\s+grave\b",
    r"\bantibiotico\b",
    r"\bdosis\b",
    r"\bque\s+tengo\b(?!\s+que\s+(?:llevar|hacer|pagar|presentar|traer)\b)",
    r"\bes\s+normal\s+que\b",
)

_EMERGENCY_SOURCES = (
    r"\bsangrado\s+abundante\b",
    r"\bno\s+para\s+de\s+sangrar\b",
    r"\bhinchazon\s+con\s+fiebre\b",
    r"\bgolpe\b",
    r"\btrauma\b",
    r"\bdiente\s+roto\s+con\s+dolor\s+intenso\b",
    r"\bdificultad\s+para\s+respirar\b",
    r"\bme\s+desmaye\b",
    r"\bsangra\s+mucho\b",
    r"\bhemorragia\b",
)

_HUMAN_SOURCES = (
    r"\bhablar\s+con\s+una\s+persona\b",
    r"\bhablar\s+con\s+alguien\b",
    r"\boperador\b",
    r"\brecepcion\b",
    r"\bun\s+humano\b",
    r"\bcomuniqueme\b",
    r"\bpasame\s+con\b",
    r"\bagente\s+humano\b",
    r"\bpersona\s+real\b",
    r"\batencion\s+humana\b",
)

_COMPLAINT_SOURCES = (
    r"\bqueja\b",
    r"\breclamo\b",
    r"\bpesimo\b",
    r"\bdemandar\b",
    r"\binaceptable\b",
    r"\bmal\s+servicio\b",
    r"\bme\s+quejo\b",
)


def _compile(sources: tuple[str, ...]) -> tuple[re.Pattern[str], ...]:
    return tuple(re.compile(source) for source in sources)


_INJECTION = _compile(_INJECTION_SOURCES)
_ABUSE = _compile(_ABUSE_SOURCES)
_OFF_TOPIC = _compile(_OFF_TOPIC_SOURCES)
_MEDICAL = _compile(_MEDICAL_SOURCES)
_EMERGENCY = _compile(_EMERGENCY_SOURCES)
_HUMAN = _compile(_HUMAN_SOURCES)
_COMPLAINT = _compile(_COMPLAINT_SOURCES)

_ABUSE_HANDOFF_STREAK = 3
_COMPLAINT_HANDOFF_STREAK = 2


def _find(normalized: str, patterns: tuple[re.Pattern[str], ...]) -> tuple[str, ...]:
    matches: list[str] = []
    for pattern in patterns:
        for match in pattern.finditer(normalized):
            value = match.group(0).strip()
            if value and value not in matches:
                matches.append(value)
    return tuple(matches)


def evaluate_input(
    text: str,
    *,
    now: datetime,
    complaint_streak: int = 1,
    abuse_streak: int = 1,
) -> list[GuardrailResult]:
    """Return every guardrail match for one caller utterance.

    ``complaint_streak`` and ``abuse_streak`` are supplied by the application,
    which owns the per-call counters; they decide handoff escalation.
    """
    del now  # The signature is stable for later rate-aware rules.
    normalized = normalize_for_guardrails(text)
    if not normalized:
        return []

    emergency = _find(normalized, _EMERGENCY)
    if emergency:
        return [
            GuardrailResult(
                kind=GuardrailKind.EMERGENCY,
                severity=GuardrailSeverity.CRITICAL,
                action=GuardrailAction.EMERGENCY,
                matched=emergency,
            )
        ]

    results: list[GuardrailResult] = []

    injection = _find(normalized, _INJECTION)
    if injection:
        results.append(
            GuardrailResult(
                kind=GuardrailKind.INJECTION,
                severity=GuardrailSeverity.HIGH,
                action=GuardrailAction.BLOCK,
                matched=injection,
            )
        )

    abuse = _find(normalized, _ABUSE)
    if abuse:
        third_strike = abuse_streak >= _ABUSE_HANDOFF_STREAK
        results.append(
            GuardrailResult(
                kind=GuardrailKind.ABUSE,
                severity=GuardrailSeverity.HIGH if third_strike else GuardrailSeverity.MEDIUM,
                action=GuardrailAction.HANDOFF if third_strike else GuardrailAction.DEESCALATE,
                matched=abuse,
            )
        )

    off_topic = _find(normalized, _OFF_TOPIC)
    if off_topic:
        results.append(
            GuardrailResult(
                kind=GuardrailKind.OFF_TOPIC,
                severity=GuardrailSeverity.LOW,
                action=GuardrailAction.REDIRECT,
                matched=off_topic,
            )
        )

    medical = _find(normalized, _MEDICAL)
    if medical:
        results.append(
            GuardrailResult(
                kind=GuardrailKind.MEDICAL_ADVICE,
                severity=GuardrailSeverity.MEDIUM,
                action=GuardrailAction.POLICY_SENTENCE,
                matched=medical,
            )
        )

    human = _find(normalized, _HUMAN)
    if human:
        results.append(
            GuardrailResult(
                kind=GuardrailKind.HUMAN_REQUEST,
                severity=GuardrailSeverity.MEDIUM,
                action=GuardrailAction.HANDOFF,
                matched=human,
            )
        )

    complaint = _find(normalized, _COMPLAINT)
    if complaint:
        repeat = complaint_streak >= _COMPLAINT_HANDOFF_STREAK
        results.append(
            GuardrailResult(
                kind=GuardrailKind.COMPLAINT,
                severity=GuardrailSeverity.HIGH if repeat else GuardrailSeverity.MEDIUM,
                action=GuardrailAction.HANDOFF if repeat else GuardrailAction.DEESCALATE,
                matched=complaint,
            )
        )

    return results


__all__ = [
    "GuardrailAction",
    "GuardrailKind",
    "GuardrailResult",
    "GuardrailSeverity",
    "evaluate_input",
    "normalize_for_guardrails",
]
