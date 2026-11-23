"""``clinic-voice sip config/status`` and the doctor check (T15)."""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from clinic_voice_agent.adapters.cli.doctor import (
    SKIP,
    WARN,
    registered_names,
    run_checks,
)
from clinic_voice_agent.adapters.cli.sip import (
    REQUIRED_KEYS,
    SIP_ENV_FILE,
    detect_lan_ip,
    prepare_environment,
    sip_config_command,
    sip_status_command,
)
from clinic_voice_agent.adapters.persistence.secrets import FileSecretStore
from clinic_voice_agent.config import Settings


def _settings() -> Settings:
    return Settings()


def test_prepare_environment_writes_private_idempotent_file(tmp_home: Path) -> None:
    environment = prepare_environment(_settings(), ip="192.168.1.50", write=True)
    path = tmp_home / SIP_ENV_FILE
    assert environment.path == path
    assert path.is_file()
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    values = dict(line.split("=", 1) for line in path.read_text().splitlines())
    assert set(values) == set(REQUIRED_KEYS)
    assert values["HOST_LAN_IP"] == "192.168.1.50"
    assert values["AUDIOSOCKET_TARGET"] == "host.docker.internal:22040"
    assert values["SIP_PASSWORD_100"] != values["SIP_PASSWORD_300"]

    again = prepare_environment(_settings(), write=True)
    assert again.values["SIP_PASSWORD_100"] == values["SIP_PASSWORD_100"]
    assert again.values["AMI_SECRET"] == values["AMI_SECRET"]
    assert again.values["HOST_LAN_IP"] == "192.168.1.50"


@pytest.mark.network
def test_detect_lan_ip_returns_an_address() -> None:
    assert detect_lan_ip()


def test_sip_config_prints_parameters_without_secrets(tmp_home: Path, capsys) -> None:
    assert sip_config_command(ip="192.168.1.50", write_env=True) == 0
    output = capsys.readouterr().out
    assert "192.168.1.50:22060" in output
    assert "user 100" in output
    assert "user 300" in output
    values = (tmp_home / SIP_ENV_FILE).read_text()
    for key in ("SIP_PASSWORD_100", "SIP_PASSWORD_300", "AMI_SECRET"):
        secret = dict(line.split("=", 1) for line in values.splitlines())[key]
        assert secret not in output


def test_sip_config_without_write_env_does_not_create_the_file(tmp_home: Path) -> None:
    assert sip_config_command(ip="192.168.1.50", write_env=False) == 0
    assert not (tmp_home / SIP_ENV_FILE).exists()


def test_sip_status_reports_not_listening(tmp_home: Path, capsys) -> None:
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("CLINIC_AUDIOSOCKET_PORT", "22999")
    try:
        assert sip_status_command() == 0
    finally:
        monkeypatch.undo()
    output = capsys.readouterr().out
    assert "audiosocket: not listening" in output
    assert "ami: not configured" in output


def test_sip_doctor_check_is_registered_and_optional(tmp_home: Path) -> None:
    assert "sip" in registered_names()
    settings = _settings()
    skipped = [item for item in run_checks(settings, offline=True) if item.name == "sip"]
    assert skipped
    assert skipped[0].status == SKIP
    disabled = [item for item in run_checks(settings, offline=False) if item.name == "sip"]
    assert disabled
    assert disabled[0].status == WARN
    assert disabled[0].required is False


def test_sip_config_twilio_writes_a_private_token_without_echoing_it(
    tmp_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert sip_config_command(ip="192.168.1.50", write_env=False, twilio=True) == 0
    output = capsys.readouterr().out
    assert "Twilio Media Streams" in output
    assert "TOKEN_AQUI" in output
    assert "audio/x-mulaw" in output
    token = FileSecretStore(_settings().secrets_path).get("twilio_stream_token")
    assert token
    assert token not in output
    assert (tmp_home / "secrets.json").is_file()
    if os.name == "posix":
        assert stat.S_IMODE((tmp_home / "secrets.json").stat().st_mode) == 0o600
