"""``clinic-voice serve``: API + SPA server with an offline demo mode (T14)."""

from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
import threading
import webbrowser
from pathlib import Path
from typing import Any

import typer
import uvicorn
from sqlalchemy import func, select

from clinic_voice_agent.adapters.api.app import create_app
from clinic_voice_agent.adapters.api.auth import hash_password
from clinic_voice_agent.adapters.audio.model_store import ModelStore
from clinic_voice_agent.adapters.audio.piper_sidecar import SidecarManager
from clinic_voice_agent.adapters.persistence.db import make_engine, session_scope, upgrade_to_head
from clinic_voice_agent.adapters.persistence.models import User
from clinic_voice_agent.adapters.persistence.seed import create_demo_users, seed_demo
from clinic_voice_agent.bootstrap import resource_kb_root
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock, SystemClock

DEMO_CREDENTIALS_FILE = "demo-credentials.json"
EXIT_ENVIRONMENT = 3


def _write_private_json(path: Path, payload: dict[str, Any]) -> None:
    """Write a JSON file with 0600 permissions atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    finally:
        os.chmod(temporary, stat.S_IRUSR | stat.S_IWUSR)
    temporary.replace(path)


def _demo_settings(base: Settings) -> Settings:
    """Force deterministic offline adapters and a seeded data directory."""
    home = (
        base.home
        if os.environ.get("CLINIC_HOME")
        else Path(tempfile.mkdtemp(prefix="clinic-voice-demo-"))
    )
    demo_script = resource_kb_root() / "demo" / "booking-demo.llm.yaml"
    demo_stt = resource_kb_root() / "demo" / "booking-demo.txt"
    values = base.model_dump()
    values.update(
        home=home,
        demo=True,
        llm_provider="fake",
        fake_llm_delay_s=0.02,
        embed_provider="fake",
        stt_provider="fake",
        tts_engine="fake",
        llm_script=base.llm_script or demo_script,
        stt_script=base.stt_script or demo_stt,
        recording_enabled=False,
        sip_enabled=False,
        twilio_enabled=False,
    )
    return Settings.model_validate(values)


def _prepare_home(settings: Settings) -> dict[str, str]:
    """Migrate, seed the demo dataset and create the demo operator accounts."""
    engine = make_engine(settings.data_dir)
    upgrade_to_head(settings.data_dir)
    seed_demo(engine, FakeClock(DEMO_NOW))
    with session_scope(engine) as session:
        passwords = create_demo_users(session)
    if passwords:
        _write_private_json(settings.data_dir / DEMO_CREDENTIALS_FILE, passwords)
    engine.dispose()
    return passwords


def _ensure_admin(settings: Settings) -> None:
    """Create the first admin from a prompt/TTY or ``CLINIC_ADMIN_PASSWORD``."""
    engine = make_engine(settings.data_dir)
    upgrade_to_head(settings.data_dir)
    with session_scope(engine) as session:
        count = session.scalar(select(func.count()).select_from(User)) or 0
        if count:
            return
        password = os.environ.get("CLINIC_ADMIN_PASSWORD")
        if not password:
            if not sys.stdin.isatty():
                typer.echo(
                    "serve: no operator accounts exist; set CLINIC_ADMIN_PASSWORD or run "
                    "`clinic-voice seed --demo-users` first",
                    err=True,
                )
                raise typer.Exit(EXIT_ENVIRONMENT)
            password = typer.prompt("Admin password", hide_input=True, confirmation_prompt=True)
        if len(password) < 8:
            typer.echo("serve: the admin password must have at least 8 characters", err=True)
            raise typer.Exit(EXIT_ENVIRONMENT)
        session.add(
            User(
                username="admin",
                password_hash=hash_password(password),
                role="admin",
                disabled=False,
                created_at=SystemClock().now(),
            )
        )
    typer.echo("serve: created the admin account")


def _maybe_start_tts(settings: Settings, manage: bool) -> SidecarManager | None:
    if not manage or settings.tts_engine == "fake":
        return None
    manager = SidecarManager(settings)
    if not manager.venv_python.is_file():
        typer.echo(
            "serve: Piper sidecar not installed; run `clinic-voice tts install` "
            "or use --manage-tts/--no-manage-tts"
        )
        return None
    if not ModelStore.bundled(settings.home).is_installed("voice", settings.tts_voice):
        typer.echo(f"serve: voice {settings.tts_voice} is not downloaded; skipping sidecar")
        return None
    try:
        manager.start()
    except Exception as error:
        typer.echo(f"serve: could not start the Piper sidecar: {error}", err=True)
        return None
    return manager


def serve_command(
    *,
    demo: bool,
    host: str,
    port: int,
    no_open: bool,
    manage_tts: bool,
    sip: bool,
) -> int:
    """Run the API and SPA with uvicorn; returns a process exit code."""
    base = Settings()
    settings = _demo_settings(base) if demo else base
    if host not in {"127.0.0.1", "localhost"}:
        typer.echo(
            f"serve: warning: binding {host} exposes the operator console to the network",
            err=True,
        )
    if settings.demo:
        credentials = _prepare_home(settings)
        if credentials:
            typer.echo(
                "serve: demo users created; passwords are in "
                f"{settings.data_dir / DEMO_CREDENTIALS_FILE}"
            )
        else:
            typer.echo("serve: demo dataset ready")
    else:
        _ensure_admin(settings)
    if sip and not settings.sip_enabled:
        settings = settings.model_copy(update={"sip_enabled": True})
    sidecar = _maybe_start_tts(settings, manage_tts)
    app = create_app(settings)
    url = f"http://{host}:{port}"
    typer.echo(f"serve: {url}")
    if not no_open:
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    try:
        uvicorn.run(app, host=host, port=port, log_config=None, log_level="info")
    finally:
        if sidecar is not None:
            sidecar.stop()
    return 0


__all__ = [
    "DEMO_CREDENTIALS_FILE",
    "serve_command",
]
