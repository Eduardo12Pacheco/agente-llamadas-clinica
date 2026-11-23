"""Admin CLI: seed, audit verify and privacy erase (T10, S2/S13)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import typer

from clinic_voice_agent.adapters.persistence.audit import AuditEvent, SqliteAuditLog
from clinic_voice_agent.adapters.persistence.db import (
    make_engine,
    session_scope,
    upgrade_to_head,
)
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
    "seed_command",
]
