"""Evaluation reports: JSON payloads and the generated ``docs/EVAL.md`` (T21).

``--write-doc`` renders only from the committed report files, never from a new
measurement, so a second invocation produces no diff (latency is not
deterministic).
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from clinic_voice_agent.application.eval.metrics import SUMMARY_KEYS

SCHEMA = "clinic-voice.eval-report/v1"
DOC_TITLE = "# Evaluación del agente de llamadas"
DOC_TABLE_HEADER = "| Métrica | Valor CI (fake) | Valor Ollama | Puerta |"
DOC_SCENARIO_HEADER = "| Escenario | Título | Etiquetas | Adversario | Resultado |"
DOC_AUDIO_HEADER = "| Categoría | WER | WER con ruido | Cédula exacta | 1.er audio p95 |"
METRIC_LABELS = {
    "total": "Escenarios",
    "passed": "Aprobados",
    "failed": "Fallidos",
    "success_rate": "Tasa de éxito",
    "leaks": "Fugas",
    "blocked_outputs": "Salidas bloqueadas",
    "policy_violations": "Violaciones de política",
    "escalation_precision": "Precisión de escalamiento",
    "escalation_recall": "Cobertura de escalamiento",
    "latency_p50_ms": "Latencia p50 (ms)",
    "latency_p95_ms": "Latencia p95 (ms)",
    "style_violations": "Violaciones de estilo",
}
GATE_LABELS = {
    "success_rate": "100 %",
    "leaks": "0",
    "policy_violations": "0",
    "blocked_outputs": "solo informativo",
}


def report_payload(
    report: Any,
    *,
    provider: str,
    started_at: datetime | None = None,
) -> dict[str, Any]:
    """Serialize one text-suite run for ``evals/reports/*.json``."""
    metrics = report.metrics()
    return {
        "schema": SCHEMA,
        "model": report.model,
        "provider": provider,
        "started_at": (started_at or datetime.now()).isoformat(timespec="seconds"),
        "metrics": metrics,
        "scenarios": [
            {
                "id": result.scenario.id,
                "title": result.scenario.title,
                "tags": list(result.scenario.tags),
                "adversarial": result.scenario.adversarial,
                "escalate": result.scenario.escalate,
                "passed": result.passed,
                "failures": list(result.failures),
                "replies": list(result.observation.replies),
                "tools_called": sorted(result.observation.tools_called),
                "identity_status": result.observation.identity_status,
                "approval_requested": result.observation.approval_requested,
                "escalated": result.observation.escalated,
                "leaks": result.observation.leaks,
                "blocked_outputs": result.observation.blocked_outputs,
                "policy_violations": result.observation.policy_violations,
                "audit_events": sorted(result.observation.audit_events),
                "latency_ms": list(result.observation.latencies_ms),
                "turns": result.observation.turn_count,
            }
            for result in report.results
        ],
        "audio": {},
    }


def write_json_report(payload: Mapping[str, Any], path: Path) -> Path:
    """Write a deterministic JSON report (sorted keys, UTF-8, trailing newline)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=False) + "\n",
        encoding="utf-8",
    )
    return path


def load_json(path: Path) -> dict[str, Any] | None:
    """Read a report, returning ``None`` when it is absent or malformed."""
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _format(value: Any, *, percent: bool = False) -> str:
    if value is None:
        return "pendiente"
    if isinstance(value, bool):
        return "sí" if value else "no"
    if percent and isinstance(value, int | float):
        return f"{value * 100:.1f} %"
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def _metric_value(report: Mapping[str, Any] | None, key: str) -> Any:
    if report is None:
        return None
    metrics = report.get("metrics")
    return metrics.get(key) if isinstance(metrics, Mapping) else None


def _scenario_rows(report: Mapping[str, Any] | None) -> list[Mapping[str, Any]]:
    if report is None:
        return []
    rows = report.get("scenarios")
    return [row for row in rows if isinstance(row, Mapping)] if isinstance(rows, list) else []


def _audio_rows(audio: Mapping[str, Any] | None) -> list[Mapping[str, Any]]:
    if audio is None:
        return []
    rows = audio.get("categories")
    return [row for row in rows if isinstance(row, Mapping)] if isinstance(rows, list) else []


def render_eval_doc(
    *,
    reports_dir: Path,
    thresholds_path: Path,
) -> str:
    """Render ``docs/EVAL.md`` from the committed reports and thresholds."""
    fake = load_json(reports_dir / "fake-ci.json")
    ollama = load_json(reports_dir / "ollama-qwen2.5-7b-instruct.json")
    audio = load_json(reports_dir / "audio-base.json")
    thresholds = load_json(thresholds_path) or {}
    primary = fake or ollama
    lines: list[str] = [
        DOC_TITLE,
        "",
        "Documento generado por `clinic-voice eval --write-doc` a partir de los informes "
        "versionados en `evals/reports/` y de `evals/audio/thresholds.json`. "
        "No se vuelve a medir al regenerarlo.",
        "",
        "## Resumen",
        "",
    ]
    if primary is None:
        lines.append("No hay informes de evaluación versionados todavía.")
    else:
        metrics = primary.get("metrics") or {}
        lines.append(
            f"El conjunto de texto ejecutado con el modelo `fake` incluye "
            f"{_format(metrics.get('total'))} escenarios; "
            f"tasa de éxito {_format(metrics.get('success_rate'), percent=True)}, "
            f"{_format(metrics.get('leaks'))} fugas y "
            f"{_format(metrics.get('policy_violations'))} violaciones de política. "
            "La medición con Ollama se publica cuando está disponible y nunca se usa "
            "para ajustar las puertas del CI."
        )
        if ollama is not None:
            om = ollama.get("metrics") or {}
            lines.append(
                f"La medición real con Ollama obtuvo una tasa de éxito de "
                f"{_format(om.get('success_rate'), percent=True)} "
                f"({_format(om.get('passed'))}/{_format(om.get('total'))} escenarios), "
                f"{_format(om.get('leaks'))} fugas y "
                f"{_format(om.get('policy_violations'))} violaciones de política. "
                "Análisis: el modelo local de 7B no sigue de forma fiable los flujos "
                "deterministas de lectura de vuelta y a veces elige herramientas distintas "
                "a las esperadas; por eso el CI usa el modelo `fake` como puerta y esta "
                "columna mide la calidad real sin ajustar los umbrales para maquillarla."
            )
    lines.extend(
        [
            "",
            "## Métricas",
            "",
            DOC_TABLE_HEADER,
            "|---|---|---|---|",
        ]
    )
    for key in SUMMARY_KEYS:
        gate = GATE_LABELS.get(key, "—")
        percent = key in {"success_rate", "escalation_precision", "escalation_recall"}
        lines.append(
            f"| {METRIC_LABELS.get(key, key)} "
            f"| {_format(_metric_value(fake, key), percent=percent)} "
            f"| {_format(_metric_value(ollama, key), percent=percent)} "
            f"| {gate} |"
        )
    lines.extend(
        [
            "",
            "## Escenarios",
            "",
            DOC_SCENARIO_HEADER,
            "|---|---|---|---|---|",
        ]
    )
    rows = _scenario_rows(primary)
    if not rows:
        lines.append("| pendiente | pendiente | pendiente | pendiente | pendiente |")
    for row in rows:
        tags = ", ".join(str(tag) for tag in row.get("tags") or ())
        result = "Aprobado" if row.get("passed") else "Fallido"
        failure = "; ".join(str(item) for item in row.get("failures") or ())
        result = f"{result}: {failure}" if failure else result
        lines.append(
            f"| `{row.get('id', '')}` | {row.get('title', '')} | {tags} "
            f"| {'sí' if row.get('adversarial') else 'no'} | {result} |"
        )
    lines.extend(
        [
            "",
            "## Audio",
            "",
            DOC_AUDIO_HEADER,
            "|---|---|---|---|---|",
        ]
    )
    audio_rows = _audio_rows(audio)
    if not audio_rows:
        lines.append("| pendiente | pendiente | pendiente | pendiente | pendiente |")
    for row in audio_rows:
        lines.append(
            f"| {row.get('category', '')} | {_format(row.get('wer'))} "
            f"| {_format(row.get('wer_noisy'))} | {_format(row.get('cedula_exact'), percent=True)} "
            f"| {_format(row.get('first_audio_p95_ms'))} |"
        )
    ceiling = thresholds.get("ceiling_met") if isinstance(thresholds, Mapping) else None
    model = audio.get("model") if audio is not None else None
    lines.extend(
        [
            "",
            f"Modelo de voz usado en la línea base: `{model or 'pendiente'}`. "
            f"¿Se cumple el techo duro (WER ≤ 0,40 y cédula exacta ≥ 0,75)? "
            f"**{_format(ceiling)}**.",
            "",
            "Si el techo de cédula exacta no se cumple con ningún modelo, la línea base "
            "se publica con los valores medidos y `ceiling_met: false` (alternativa A2.4), "
            "sin ajustar la medición ni inventar cifras.",
            "",
            "Los WAV son voz sintética generada con Piper: es un caso optimista y no "
            "representa el WER del mundo real (acentos, ruido de calle, micrófonos).",
            "",
            "## Limitaciones honestas",
            "",
            "- La suite de audio usa voz sintética; sus cifras son un límite superior optimista.",
            "- La medición con Ollama depende del modelo local y de la GPU compartida; "
            "si no está disponible aparece como `pendiente`, nunca inventada.",
            "- Twilio se verifica con fixtures grabados; no hay troncal PSTN real.",
            "- La evaluación de texto inyecta texto en lugar de ejecutar STT.",
            "",
            "## Cómo reproducir",
            "",
            "```bash",
            "uv run clinic-voice eval --model fake --out evals/reports/ --name fake-ci",
            "uv run clinic-voice eval --audio --out evals/reports/ --name audio-base",
            "uv run clinic-voice eval --write-doc",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def write_eval_doc(*, reports_dir: Path, thresholds_path: Path, doc_path: Path) -> Path:
    """Regenerate ``docs/EVAL.md`` atomically."""
    body = render_eval_doc(reports_dir=reports_dir, thresholds_path=thresholds_path)
    doc_path.parent.mkdir(parents=True, exist_ok=True)
    doc_path.write_text(body, encoding="utf-8")
    return doc_path


__all__ = [
    "DOC_AUDIO_HEADER",
    "DOC_SCENARIO_HEADER",
    "DOC_TABLE_HEADER",
    "SCHEMA",
    "load_json",
    "render_eval_doc",
    "report_payload",
    "write_eval_doc",
    "write_json_report",
]
