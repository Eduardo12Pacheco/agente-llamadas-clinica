"""Command line interface for the clinic voice agent (T10)."""

from __future__ import annotations

from pathlib import Path

import typer

from clinic_voice_agent import __version__
from clinic_voice_agent.adapters.cli.chat import run_chat

app = typer.Typer(
    name="clinic-voice",
    help="Local-first receptionist voice agent for Clinica Dental Ceibo.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_show_locals=False,
)


@app.callback()
def main() -> None:
    """Local-first receptionist voice agent for Clinica Dental Ceibo."""


@app.command()
def version() -> None:
    """Print the installed clinic-voice version."""
    typer.echo(f"clinic-voice {__version__}")


@app.command()
def chat(  # noqa: PLR0913, PLR0917 - CLI options map one-to-one
    demo: bool = typer.Option(
        False, "--demo", help="Offline scripted demo with a temporary data directory."
    ),
    script: Path | None = typer.Option(
        None, "--script", help="Caller script file (comments and blank lines ignored)."
    ),
    llm_script: Path | None = typer.Option(
        None, "--llm-script", help="YAML script for the deterministic fake model."
    ),
    llm: str | None = typer.Option(
        None, "--llm", help="Override the provider: ollama, openai or fake."
    ),
    call_id: str | None = typer.Option(None, "--call-id", help="Use this call id."),
    channel: str = typer.Option(
        "text", "--channel", help="Channel label recorded on the call."
    ),
) -> None:
    """Interactive terminal session (or script) that prints tools and policy decisions."""
    try:
        code = run_chat(
            demo=demo,
            script=script,
            llm_script=llm_script,
            llm=llm,
            call_id=call_id,
            channel=channel,
        )
    except (ValueError, FileNotFoundError) as error:
        typer.echo(f"clinic-voice chat: {error}", err=True)
        raise typer.Exit(1) from error
    raise typer.Exit(code)
