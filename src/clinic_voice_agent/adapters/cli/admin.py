"""Admin CLI: seed, audit verify, privacy erase and recordings retention (T10/T16)."""

from __future__ import annotations

import json
import os
import secrets
from datetime import timedelta
from pathlib import Path

import typer

from clinic_voice_agent.adapters.persistence.audit import AuditEvent, SqliteAuditLog
from clinic_voice_agent.adapters.persistence.db import (
    make_engine,
    session_scope,
    upgrade_to_head,
)
from clinic_voice_agent.adapters.persistence.secrets import FileSecretStore
from clinic_voice_agent.adapters.persistence.seed import (
    create_demo_users,
    render_demo_rows,
    seed_demo,
)
from clinic_voice_agent.application.services import ServiceBundle
from clinic_voice_agent.application.services.privacy import PrivacyService
from clinic_voice_agent.bootstrap import build_services
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.clock import DEMO_NOW, Clock, OffsetClock, SystemClock


def _clock(settings: Settings) -> Clock:
    return OffsetClock(DEMO_NOW) if settings.demo else SystemClock()


def seed_command(
    *,
    demo_users: bool = False,
    reset: bool = False,
    write_credentials: Path | None = None,
    print_patients: bool = False,
) -> int:
    """Seed the deterministic demo database and optionally the operator users."""
    settings = Settings()
    upgrade_to_head(settings.data_dir)
    engine = make_engine(settings.data_dir)
    clock = _clock(settings)
    report = seed_demo(engine, clock, reset=reset)
    audit = SqliteAuditLog(engine, clock=clock)
    for table, count in (
        ("patients", report.patients),
        ("clinical_records", report.clinical_records),
        ("appointments", report.appointments),
    ):
        audit.append(
            event=AuditEvent.DATA_SEEDED.value,
            actor="seed",
            call_id=None,
            payload={"table": table, "count": count},
        )
    typer.echo(
        f"patients={report.patients} appointments={report.appointments} "
        f"minors={report.minors} clinical_records={report.clinical_records}"
    )
    if print_patients:
        typer.echo(render_demo_rows(engine))
    if demo_users:
        with session_scope(engine) as session:
            passwords = create_demo_users(session)
        if passwords:
            _write_credentials(passwords, write_credentials, settings)
        else:
            typer.echo("demo users already exist; passwords were not changed")
    return 0


def _write_credentials(passwords: dict[str, str], target: Path | None, settings: Settings) -> None:
    path = target or (settings.data_dir / "demo-credentials.json")
    payload = {"passwords": passwords}
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    shown = str(path) if target is not None else path.name
    typer.echo(f"demo credentials written to {shown} (mode 0600)")


def audit_verify_command() -> int:
    """Verify the hash chain; exit 1 and print the first bad sequence on tampering."""
    settings = Settings()
    upgrade_to_head(settings.data_dir)
    engine = make_engine(settings.data_dir)
    status = SqliteAuditLog(engine, clock=_clock(settings)).verify()
    if status.ok:
        typer.echo(f"Cadena íntegra · {status.count} eventos")
        return 0
    typer.echo(f"Cadena alterada en el evento #{status.first_bad_seq} (de {status.count} eventos)")
    return 1


def privacy_erase_command(patient_id: str, *, yes: bool = False) -> int:
    """Anonymize P1-P3 data for one patient and append a tombstone event."""
    settings = Settings()
    if not yes and not typer.confirm(f"¿Eliminar los datos personales del paciente {patient_id}?"):
        typer.echo("operación cancelada")
        return 1
    upgrade_to_head(settings.data_dir)
    engine = make_engine(settings.data_dir)
    clock = _clock(settings)
    services: ServiceBundle = build_services(engine, clock, settings)
    privacy: PrivacyService = services.privacy
    erased = privacy.erase(patient_id, actor="cli")
    if not erased:
        typer.echo(f"paciente no encontrado: {patient_id}")
        return 1
    typer.echo(f"datos personales eliminados: {patient_id}")
    return 0


__all__ = [
    "audit_verify_command",
    "privacy_erase_command",
    "recordings_purge_command",
    "seed_command",
    "twilio_config_command",
]


def recordings_purge_command(days: int | None = None) -> int:
    """Delete recordings older than the retention window and clear their paths."""
    settings = Settings()
    retention = settings.recording_retention_days if days is None else days
    if retention < 0:
        typer.echo("recordings purge: --days must be zero or positive", err=True)
        return 2
    upgrade_to_head(settings.data_dir)
    engine = make_engine(settings.data_dir)
    clock = _clock(settings)
    services: ServiceBundle = build_services(engine, clock, settings)
    now = clock.now()
    window = timedelta(days=retention)
    purged = 0
    for call in services.calls_repo.list_with_recordings():
        if not call.recording_path:
            continue
        # A fresh process restarts the demo/offset clock from its base, so a
        # stored timestamp can be a few milliseconds "ahead"; clamp it to zero.
        age = max(timedelta(0), now - call.started_at)
        if age < window:
            continue
        path = settings.recordings_dir / Path(call.recording_path).name
        try:
            path.unlink(missing_ok=True)
        except OSError as error:
            typer.echo(f"recordings purge: could not delete {path.name}: {error}", err=True)
            continue
        services.calls_repo.update(call.id, recording_path=None)
        services.audit.append(
            event="privacy.recording_purged",
            actor="cli",
            call_id=call.id,
            payload={"file": path.name, "retention_days": retention},
        )
        purged += 1
    typer.echo(f"recordings purged: {purged}")
    return 0


def twilio_config_command(*, public_url: str | None = None) -> int:
    """Create the Media Streams token and print the TwiML template (no secret echoed)."""
    settings = Settings()
    store = FileSecretStore(settings.secrets_path)
    token = store.get("twilio_stream_token")
    if not token:
        token = secrets.token_urlsafe(24)
        store.set("twilio_stream_token", token)
        typer.echo(f"twilio stream token written to {settings.secrets_path} (0600)")
    else:
        typer.echo(f"twilio stream token already configured in {settings.secrets_path}")
    base = (public_url or settings.twilio_public_url or "https://TU-HOST-PUBLICO").rstrip("/")
    public = base.replace("https://", "wss://").replace("http://", "ws://")
    typer.echo("Twilio Media Streams")
    typer.echo(
        f"  enabled:            {str(settings.twilio_enabled).lower()} (CLINIC_TWILIO_ENABLED)"
    )
    typer.echo("  codec:              audio/x-mulaw, 8000 Hz, mono")
    typer.echo("  signature:          X-Twilio-Signature checked when TWILIO_AUTH_TOKEN is set")
    typer.echo("  TwiML:")
    typer.echo(
        '    <Response><Connect><Stream url="'
        f'{public}/api/v1/ws/twilio/TOKEN_AQUI"/></Connect></Response>'
    )
    typer.echo("  Replace TOKEN_AQUI with the value stored in secrets.json; it is never printed.")
    return 0
