"""PyInstaller entry point for the ``clinic-voice`` console application (T22)."""

from clinic_voice_agent.adapters.cli.main import app

if __name__ == "__main__":
    app()
