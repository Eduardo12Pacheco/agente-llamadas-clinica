"""``clinic-voice sip``: softphone parameters, secrets and status probes (T15)."""

from __future__ import annotations

import asyncio
import contextlib
import os
import secrets
import socket
from dataclasses import dataclass
from pathlib import Path

import typer

from clinic_voice_agent.adapters.cli.doctor import (
    OK,
    SKIP,
    WARN,
    CheckResult,
    register_check,
)
from clinic_voice_agent.adapters.telephony.ami import AmiClient
from clinic_voice_agent.config import Settings

SIP_ENV_FILE = "sip.env"
LAN_PROBE_TARGET = ("10.255.255.255", 1)
REQUIRED_KEYS = (
    "HOST_LAN_IP",
    "SIP_PASSWORD_100",
    "SIP_PASSWORD_300",
    "AMI_SECRET",
    "AUDIOSOCKET_TARGET",
)


@dataclass(frozen=True, slots=True)
class SipEnvironment:
    """Values written to ``<home>/sip.env`` for Docker Compose."""

    values: dict[str, str]
    path: Path
    exists: bool


def detect_lan_ip() -> str:
    """Return the LAN address used for SIP/SDP without sending any packet."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(LAN_PROBE_TARGET)
        return str(sock.getsockname()[0])
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def _parse_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def _write_env(path: Path, values: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            for key in REQUIRED_KEYS:
                handle.write(f"{key}={values[key]}\n")
    finally:
        os.chmod(temporary, 0o600)
    temporary.replace(path)


def prepare_environment(
    settings: Settings, *, ip: str | None = None, write: bool = True
) -> SipEnvironment:
    """Load (or create) ``sip.env`` keeping existing secrets idempotently."""
    path = settings.data_dir / SIP_ENV_FILE
    existing = _parse_env(path)
    resolved_ip = ip or existing.get("HOST_LAN_IP") or detect_lan_ip()
    values = {
        "HOST_LAN_IP": resolved_ip,
        "SIP_PASSWORD_100": existing.get("SIP_PASSWORD_100") or secrets.token_urlsafe(18),
        "SIP_PASSWORD_300": existing.get("SIP_PASSWORD_300") or secrets.token_urlsafe(18),
        "AMI_SECRET": existing.get("AMI_SECRET") or secrets.token_urlsafe(24),
        "AUDIOSOCKET_TARGET": existing.get("AUDIOSOCKET_TARGET") or "host.docker.internal:22040",
    }
    if write:
        _write_env(path, values)
    return SipEnvironment(values=values, path=path, exists=write or path.is_file())


def sip_config_command(*, ip: str | None, write_env: bool, twilio: bool = False) -> int:
    """Print the softphone parameters and optionally write ``sip.env``."""
    settings = Settings()
    environment = prepare_environment(settings, ip=ip, write=write_env)
    values = environment.values
    typer.echo("SIP softphone parameters")
    typer.echo(f"  domain:            {values['HOST_LAN_IP']}:22060")
    typer.echo("  transport:         UDP (also TCP)")
    typer.echo("  caller:            user 100")
    typer.echo("  human operator:    user 300")
    typer.echo("  AMI:               127.0.0.1:22050 user clinic")
    typer.echo(f"  AudioSocket:       {values['AUDIOSOCKET_TARGET']}")
    if write_env:
        typer.echo(f"  secrets:           {environment.path} (0600)")
    else:
        typer.echo("  secrets:           not written; pass --write-env to create sip.env")
    typer.echo("  Passwords are never printed; read them from sip.env.")
    if twilio:
        from clinic_voice_agent.adapters.cli.admin import (  # noqa: PLC0415 - CLI composition
            twilio_config_command,
        )

        typer.echo("")
        return twilio_config_command(public_url=settings.twilio_public_url)
    return 0


async def _probe_audiosocket(host: str, port: int) -> bool:
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=0.5)
    except (OSError, TimeoutError):
        return False
    del reader
    writer.close()
    with contextlib.suppress(OSError):
        await writer.wait_closed()
    return True


def sip_status_command() -> int:
    """Print the AudioSocket listener and AMI status; always exit 0."""
    settings = Settings()
    listening = asyncio.run(_probe_audiosocket("127.0.0.1", settings.audiosocket_port))
    typer.echo(f"audiosocket: {'listening' if listening else 'not listening'}")
    secret = settings.ami_secret.get_secret_value() if settings.ami_secret else None
    if secret is None:
        typer.echo("ami: not configured")
        typer.echo("endpoints: 100=offline 300=offline")
        return 0
    client = AmiClient(settings.ami_host, settings.ami_port, settings.ami_user, secret)
    status = asyncio.run(client.status())
    if not status.ok:
        typer.echo(f"ami: unreachable ({status.detail})")
        typer.echo("endpoints: 100=offline 300=offline")
        return 0
    typer.echo("ami: ok")
    typer.echo(
        "endpoints: "
        f"100={status.endpoints.get('100', 'offline')} "
        f"300={status.endpoints.get('300', 'offline')}"
    )
    return 0


def _ami_secret(settings: Settings) -> str | None:
    if settings.ami_secret is not None:
        return settings.ami_secret.get_secret_value()
    from clinic_voice_agent.adapters.persistence.secrets import FileSecretStore  # noqa: PLC0415

    return FileSecretStore(settings.secrets_path).get("ami_secret")


@register_check("sip", required=False)
def _check_sip(settings: Settings, offline: bool) -> CheckResult:
    """Doctor check registered by T15; optional and never fails the command."""
    if offline:
        return CheckResult("sip", SKIP, "skipped by --offline", network=True)
    if not settings.sip_enabled:
        return CheckResult("sip", WARN, "disabled (CLINIC_SIP_ENABLED=false)")
    listening = asyncio.run(_probe_audiosocket("127.0.0.1", settings.audiosocket_port))
    detail = f"audiosocket {'listening' if listening else 'not listening'} on "
    detail += f"{settings.audiosocket_host}:{settings.audiosocket_port}"
    return CheckResult("sip", OK if listening else WARN, detail)


__all__ = [
    "SIP_ENV_FILE",
    "SipEnvironment",
    "detect_lan_ip",
    "prepare_environment",
    "sip_config_command",
    "sip_status_command",
]
