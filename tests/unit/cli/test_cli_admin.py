"""CLI admin commands: seed, audit verify and privacy erase (T10, S2/S13)."""

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import text
from typer.testing import CliRunner

from clinic_voice_agent.adapters.cli import admin as admin_module
from clinic_voice_agent.adapters.cli.main import app
from clinic_voice_agent.adapters.persistence.db import make_engine
from clinic_voice_agent.application.services import ServiceBundle
from clinic_voice_agent.bootstrap import build_services
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock

RUNNER = CliRunner()


def _invoke(home: Path, *args: str, demo: bool = False) -> object:
    env = {"CLINIC_HOME": str(home)}
    if demo:
        env["CLINIC_DEMO"] = "true"
    return RUNNER.invoke(app, list(args), env=env)


def test_seed_is_idempotent_and_prints_counts(tmp_path: Path) -> None:
    home = tmp_path / "home"
    first = _invoke(home, "seed")
    assert first.exit_code == 0, first.output
    assert "60" in first.output
    second = _invoke(home, "seed")
    assert second.exit_code == 0, second.output
    engine = make_engine(home)
    with engine.connect() as connection:
        patients = connection.execute(text("select count(*) from patients")).scalar_one()
    assert patients == 60


def test_seed_can_write_demo_credentials_without_echoing_them(tmp_path: Path) -> None:
    home = tmp_path / "home"
    credentials = tmp_path / "credentials.json"
    result = _invoke(home, "seed", "--demo-users", "--write-credentials", str(credentials))
    assert result.exit_code == 0, result.output
    assert credentials.exists()
    assert "password" in credentials.read_text(encoding="utf-8")
    assert "password" not in result.output.lower()


@pytest.mark.skipif(os.name != "posix", reason="Windows does not enforce POSIX 0600 file modes")
def test_demo_credentials_file_is_private_on_posix(tmp_path: Path) -> None:
    home = tmp_path / "home"
    credentials = tmp_path / "credentials.json"
    result = _invoke(home, "seed", "--demo-users", "--write-credentials", str(credentials))
    assert result.exit_code == 0, result.output
    assert oct(credentials.stat().st_mode & 0o777) == "0o600"


def test_audit_verify_detects_tampering(tmp_path: Path) -> None:
    home = tmp_path / "home"
    assert _invoke(home, "seed").exit_code == 0
    ok = _invoke(home, "audit", "verify")
    assert ok.exit_code == 0, ok.output
    assert "Cadena íntegra" in ok.output
    engine = make_engine(home)
    with engine.begin() as connection:
        count = connection.execute(text("select count(*) from audit_events")).scalar_one()
        assert count >= 2
        connection.execute(text("update audit_events set payload='{}' where seq=2"))
    broken = _invoke(home, "audit", "verify")
    assert broken.exit_code == 1, broken.output
    assert "2" in broken.output


def test_privacy_erase_anonymizes_and_keeps_the_chain_valid(tmp_path: Path) -> None:
    home = tmp_path / "home"
    assert _invoke(home, "seed").exit_code == 0
    erased = _invoke(home, "privacy", "erase", "P0010", "--yes")
    assert erased.exit_code == 0, erased.output
    verify = _invoke(home, "audit", "verify")
    assert verify.exit_code == 0, verify.output
    engine = make_engine(home)
    with engine.connect() as connection:
        name = connection.execute(
            text("select full_name from patients where id='P0010'")
        ).scalar_one()
    assert name.startswith("Paciente eliminado") or "eliminado" in name.lower()


def test_recordings_purge_removes_expired_files_and_clears_the_path(tmp_path: Path) -> None:
    home = tmp_path / "home"
    assert _invoke(home, "seed").exit_code == 0
    from clinic_voice_agent.bootstrap import build_services  # noqa: PLC0415
    from clinic_voice_agent.config import Settings  # noqa: PLC0415
    from clinic_voice_agent.domain.clock import DEMO_NOW, OffsetClock  # noqa: PLC0415

    settings = Settings(home=home, demo=True, embed_provider="fake", synthetic_data=True)
    clock = OffsetClock(DEMO_NOW)
    engine = make_engine(home)
    bundle: ServiceBundle = build_services(engine, clock, settings)
    bundle.calls.start(call_id="CALL-REC", channel="wav")
    recording = settings.recordings_dir / "CALL-REC.wav"
    recording.write_bytes(b"RIFF")
    bundle.calls_repo.update("CALL-REC", recording_path="CALL-REC.wav", recording_consent=True)
    bundle.calls.end("CALL-REC", reason="hangup")
    assert recording.exists()

    kept = _invoke(home, "recordings", "purge", "--days", "30", demo=True)
    assert kept.exit_code == 0, kept.output
    assert recording.exists()

    purged = _invoke(home, "recordings", "purge", "--days", "0", demo=True)
    assert purged.exit_code == 0, purged.output
    assert not recording.exists()
    assert bundle.calls_repo.get("CALL-REC").recording_path is None  # type: ignore[union-attr]


def test_recordings_purge_defaults_to_the_configured_retention(tmp_path: Path) -> None:
    home = tmp_path / "home"
    assert _invoke(home, "seed").exit_code == 0
    removed = _invoke(home, "recordings", "purge", demo=True)
    assert removed.exit_code == 0, removed.output
    assert "0" in removed.output


def test_recordings_purge_uses_the_injected_clock(tmp_home: Path, monkeypatch) -> None:
    assert _invoke(tmp_home, "seed").exit_code == 0
    clock = FakeClock(DEMO_NOW)
    monkeypatch.setattr(admin_module, "_clock", lambda settings: clock)
    settings = Settings()
    services: ServiceBundle = build_services(make_engine(settings.data_dir), clock, settings)
    services.calls.start(
        call_id="CALL-OLD",
        channel="wav",
        now=DEMO_NOW - timedelta(days=40),
    )
    recording = settings.recordings_dir / "CALL-OLD.wav"
    recording.write_bytes(b"RIFF")
    services.calls_repo.update("CALL-OLD", recording_path="CALL-OLD.wav")
    result = admin_module.recordings_purge_command()
    assert result == 0
    assert not recording.exists()


def test_privacy_erase_deletes_recordings_and_keeps_the_chain_valid(tmp_path: Path) -> None:
    home = tmp_path / "home"
    assert _invoke(home, "seed").exit_code == 0
    from clinic_voice_agent.domain.clock import OffsetClock  # noqa: PLC0415

    settings = Settings(home=home, demo=True, embed_provider="fake", synthetic_data=True)
    clock = OffsetClock(DEMO_NOW)
    bundle: ServiceBundle = build_services(make_engine(home), clock, settings)
    bundle.calls.start(call_id="CALL-ERASE", channel="wav")
    bundle.calls_repo.update("CALL-ERASE", patient_id="P0001", recording_path="CALL-ERASE.wav")
    recording = settings.recordings_dir / "CALL-ERASE.wav"
    recording.write_bytes(b"RIFF")
    bundle.calls.end("CALL-ERASE", reason="hangup")

    result = _invoke(home, "privacy", "erase", "P0001", "--yes")
    assert result.exit_code == 0, result.output
    assert not recording.exists()
    assert bundle.calls_repo.get("CALL-ERASE").recording_path is None  # type: ignore[union-attr]
    engine = make_engine(home)
    with engine.connect() as connection:
        events = [
            row[0]
            for row in connection.execute(
                text("select event from audit_events order by seq desc limit 50")
            )
        ]
    assert "privacy.recording_erased" in events
    assert _invoke(home, "audit", "verify").exit_code == 0
