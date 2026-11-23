"""Mermaid export of the compiled graph (S38, T8/T10)."""

from __future__ import annotations

from typing import Any

from langgraph.graph.state import CompiledStateGraph

NODE_DESCRIPTIONS: dict[str, str] = {
    "ingest": "Normaliza el turno, expira la verificación y reinicia contadores.",
    "input_guard": "Guardrails deterministas de entrada y eventos de auditoría.",
    "agent": "Modelo conversacional; transmite frases por el filtro de salida.",
    "policy_gate": "Puerta de políticas: permisos, riesgo, confirmación y auditoría.",
    "execute_tools": "Ejecuta las llamadas autorizadas y filtra campos por clasificación.",
    "respond": "Filtro final de la respuesta completa y formato de voz.",
    "guardrail_reply": "Respuesta determinista para inyección, abuso o tema fuera de alcance.",
    "identity": "Flujo determinista de cédula y fecha de nacimiento con lectura de vuelta.",
    "readback": "Lectura de vuelta determinista antes de una escritura.",
    "confirmation": "Confirmación hablada de la lectura de vuelta pendiente.",
    "approval": "Interrupción para aprobación humana de acciones de alto riesgo.",
    "handoff": "Traspaso a recepción con ticket y resumen P0-P2.",
    "emergency": "Protocolo de emergencia con ticket urgente, sin pasar por el modelo.",
}


def render_mermaid(graph: CompiledStateGraph[Any, Any, Any, Any]) -> str:
    """Return the graph as a fenced Mermaid flowchart."""
    body = graph.get_graph().draw_mermaid().strip()
    return f"```mermaid\n{body}\n```\n"


def render_graph_document(graph: CompiledStateGraph[Any, Any, Any, Any]) -> str:
    """Render the committed ``docs/graph.md`` (title, diagram and node table)."""
    lines = [
        "# Grafo del agente de voz",
        "",
        "Documento generado por `clinic-voice graph --mermaid --write docs/graph.md`.",
        "No se edita a mano: una prueba falla si el diagrama o la tabla se desvían",
        "del grafo compilado.",
        "",
        render_mermaid(graph).strip(),
        "",
        "## Nodos",
        "",
        "| Nodo | Responsabilidad |",
        "|---|---|",
    ]
    lines.extend(f"| `{name}` | {description} |" for name, description in NODE_DESCRIPTIONS.items())
    return "\n".join(lines) + "\n"


__all__ = ["NODE_DESCRIPTIONS", "render_graph_document", "render_mermaid"]
