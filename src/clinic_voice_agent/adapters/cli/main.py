"""Command line interface for the clinic voice agent."""

from __future__ import annotations

import typer

from clinic_voice_agent import __version__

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
