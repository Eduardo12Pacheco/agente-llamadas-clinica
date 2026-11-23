"""Module entry point so ``python -m clinic_voice_agent`` behaves like the CLI."""

from __future__ import annotations

from clinic_voice_agent.adapters.cli.main import app


def main() -> None:
    """Run the ``clinic-voice`` command line application."""
    app()


if __name__ == "__main__":
    main()
