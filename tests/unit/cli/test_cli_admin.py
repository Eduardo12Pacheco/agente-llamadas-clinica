"""CLI admin commands: seed, audit verify and privacy erase (T10, S2/S13)."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import text
from typer.testing import CliRunner

from clinic_voice_agent.adapters.cli.main import app
from clinic_voice_agent.adapters.persistence.db import make_engine

RUNNER = CliRunner()


def _invoke(home: Path, *args: str) -> object:
    return RUNNER.invoke(app, list(args), env={"CLINIC_HOME": str(home)})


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
