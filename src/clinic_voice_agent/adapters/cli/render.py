"""Rich rendering helpers shared by the CLI commands (T10)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from rich.console import Console
from rich.table import Table

from clinic_voice_agent.application.agent import CallEvent

_ANONYMOUS = "anonymous"


def console() -> Console:
    """Return a console that works in pipes and CI (no colour when not a TTY)."""
    return Console(highlight=False, soft_wrap=True, markup=False)


def format_args(args: Mapping[str, Any]) -> str:
    """Render redacted tool arguments as ``key=value`` pairs."""
    return ", ".join(f"{key}={value}" for key, value in sorted(args.items()))


def event_line(event: CallEvent) -> str | None:
    """Translate a facade event into the chat transcript line (or ignore it)."""
    data = event.data
    if event.type == "tool.call":
        decision = str(data.get("decision", "allow"))
        name = str(data.get("name", ""))
        args = format_args(dict(data.get("args") or {}))
        return f"[tool] {name}({args}) -> {decision}"
    if event.type == "policy.decision":
        kind = str(data.get("kind", ""))
        reason = str(data.get("reason_code", "") or "")
        suffix = f" ({reason})" if reason else ""
        return f"[policy] {kind}{suffix}"
    if event.type == "identity.state":
        return f"[identity] {data.get('status', _ANONYMOUS)}"
    if event.type == "handoff.created":
        return f"[handoff] {data.get('reason', '')} ticket={data.get('ticket_id', '')}"
    return None


def print_events(events: Iterable[CallEvent], output: Console | None = None) -> None:
    """Print only the events that are meaningful in an operator transcript."""
    target = output or console()
    for event in events:
        line = event_line(event)
        if line is not None:
            target.print(line, style="dim")


def evaluation_table(rows: Iterable[Mapping[str, Any]]) -> Table:
    """Build the minimal evaluation results table."""
    table = Table(title="Evaluación mínima")
    table.add_column("Escenario", style="bold")
    table.add_column("Título")
    table.add_column("Resultado")
    table.add_column("Detalle")
    for row in rows:
        table.add_row(
            str(row.get("id", "")),
            str(row.get("title", "")),
            "OK" if row.get("passed") else "FALLA",
            "; ".join(str(item) for item in row.get("failures", ()) or ()),
        )
    return table


def doctor_table(checks: Iterable[Mapping[str, Any]]) -> Table:
    """Build the doctor check table."""
    table = Table(title="Diagnóstico")
    table.add_column("Comprobación", style="bold")
    table.add_column("Estado")
    table.add_column("Detalle")
    for check in checks:
        status = str(check.get("status", "ok"))
        table.add_row(
            str(check.get("name", "")),
            status,
            str(check.get("detail", "")),
        )
    return table


__all__ = [
    "console",
    "doctor_table",
    "evaluation_table",
    "event_line",
    "format_args",
    "print_events",
]
