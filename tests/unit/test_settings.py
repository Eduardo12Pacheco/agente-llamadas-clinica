"""Typed settings contract (D25, S51)."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from clinic_voice_agent.config import RUNTIME_OVERRIDABLE, Settings, get_settings

ENV_VARS = (
    "CLINIC_HOME",
    "CLINIC_PORT",
    "CLINIC_LLM_PROVIDER",
    "CLINIC_LLM_MODEL",
    "CLINIC_SYNTHETIC_DATA",
    "CLINIC_DEMO",
    "CLINIC_STT_MODEL",
    "CLINIC_AMI_SECRET",
)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()


def test_defaults_match_the_contract(tmp_path: Path) -> None:  # noqa: PLR0915
    settings = Settings(home=tmp_path)
    assert settings.home == tmp_path
    assert settings.synthetic_data is True
    assert settings.demo is False
    assert settings.host == "127.0.0.1"
    assert settings.port == 22005
    assert settings.log_level == "INFO"
    assert settings.log_format == "auto"
    assert settings.llm_provider == "ollama"
    assert settings.llm_model == "qwen2.5:7b-instruct"
    assert settings.ollama_url == "http://127.0.0.1:11434"
    assert settings.llm_temperature == pytest.approx(0.2)
    assert settings.llm_num_ctx == 8192
    assert settings.llm_timeout_s == pytest.approx(60.0)
    assert settings.llm_script is None
    assert settings.fake_llm_delay_s == pytest.approx(0.0)
    assert settings.openai_model is None
    assert settings.embed_provider == "ollama"
    assert settings.embed_model == "bge-m3"
    assert settings.embed_dim == 1024
    assert settings.stt_provider == "faster-whisper"
    assert settings.stt_model == "small"
    assert settings.stt_device == "auto"
    assert settings.stt_compute == "auto"
    assert settings.stt_cpu_threads == 0
    assert settings.tts_engine == "piper-http"
    assert settings.tts_url == "http://127.0.0.1:22030"
    assert settings.tts_voice == "es_ES-davefx-medium"
    assert settings.tts_speaker_id is None
    assert settings.tts_length_scale == pytest.approx(1.0)
    assert settings.tts_manage is True
    assert settings.vad_threshold == pytest.approx(0.5)
    assert settings.vad_neg_threshold == pytest.approx(0.35)
    assert settings.min_speech_ms == 192
    assert settings.pre_roll_ms == 320
    assert settings.end_silence_ms == 700
    assert settings.end_silence_digits_ms == 1500
    assert settings.max_utterance_ms == 20000
    assert settings.barge_in is True
    assert settings.barge_in_threshold == pytest.approx(0.7)
    assert settings.barge_in_min_ms == 288
    assert settings.no_speech_timeout_s == 8
    assert settings.no_speech_timeout_digits_s == 12
    assert settings.max_reprompts == 2
    assert settings.max_call_s == 600
    assert settings.approval_wait_s == 60
    assert settings.recording_enabled is False
    assert settings.recording_retention_days == 30
    assert settings.sip_enabled is False
    assert settings.audiosocket_host == "0.0.0.0"  # noqa: S104
    assert settings.audiosocket_port == 22040
    assert settings.audiosocket_allow == ("127.0.0.0/8,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16")
    assert settings.ami_host == "127.0.0.1"
    assert settings.ami_port == 22050
    assert settings.ami_user == "clinic"
    assert settings.ami_secret is None
    assert settings.sip_operator_extension == 300
    assert settings.twilio_enabled is False
    assert settings.twilio_stream_token is None
    assert settings.twilio_public_url is None
    assert settings.session_ttl_h == 12
    assert settings.login_max_attempts == 5
    assert settings.login_window_s == 300
    assert settings.allowed_origins == ""
    assert settings.identity_salt is None


def test_every_field_has_a_description_and_is_documented() -> None:
    for name, field in Settings.model_fields.items():
        assert field.description, f"missing description for {name}"


def test_env_prefix_and_parsing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CLINIC_HOME", str(tmp_path))
    monkeypatch.setenv("CLINIC_PORT", "22100")
    monkeypatch.setenv("CLINIC_LLM_PROVIDER", "fake")
    monkeypatch.setenv("CLINIC_SYNTHETIC_DATA", "false")
    monkeypatch.setenv("CLINIC_DEMO", "true")
    monkeypatch.setenv("CLINIC_AMI_SECRET", "super-secret")
    settings = Settings()
    assert settings.home == tmp_path
    assert settings.port == 22100
    assert settings.llm_provider == "fake"
    assert settings.synthetic_data is False
    assert settings.demo is True
    assert settings.ami_secret is not None
    assert settings.ami_secret.get_secret_value() == "super-secret"
    assert "super-secret" not in repr(settings)


def test_unknown_env_vars_are_ignored(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CLINIC_HOME", str(tmp_path))
    monkeypatch.setenv("CLINIC_NOT_A_SETTING", "x")
    assert Settings().home == tmp_path


@pytest.mark.parametrize("port", [0, 65536, -1])
def test_ports_are_validated(port: int, tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        Settings(home=tmp_path, port=port)


def test_end_silence_must_be_at_least_200_ms(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        Settings(home=tmp_path, end_silence_ms=199)


@pytest.mark.parametrize("model", ["huge", "", "SMALL"])
def test_stt_model_is_from_the_supported_set(model: str, tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        Settings(home=tmp_path, stt_model=model)


def test_openai_provider_requires_a_model(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        Settings(home=tmp_path, llm_provider="openai")
    settings = Settings(home=tmp_path, llm_provider="openai", openai_model="gpt-demo")
    assert settings.openai_model == "gpt-demo"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("vad_threshold", 1.5),
        ("vad_neg_threshold", -0.1),
        ("min_speech_ms", 0),
        ("max_call_s", 0),
        ("embed_dim", 0),
        ("tts_length_scale", 0.0),
    ],
)
def test_invalid_ranges(field: str, value: float, tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        Settings(home=tmp_path, **{field: value})


def test_paths_are_created_lazily(tmp_path: Path) -> None:
    home = tmp_path / "clinic-home"
    settings = Settings(home=home)
    assert not home.exists()
    assert settings.data_dir == home
    assert home.is_dir()
    assert settings.db_path == home / "clinic.db"
    assert settings.checkpoints_path == home / "checkpoints.db"
    assert settings.models_dir.is_dir()
    assert settings.voices_dir.is_dir()
    assert settings.recordings_dir.is_dir()
    assert settings.secrets_path == home / "secrets.json"


def test_effective_accepts_only_runtime_overrides(tmp_path: Path) -> None:
    settings = Settings(home=tmp_path, llm_model="qwen2.5:7b-instruct")
    changed = settings.effective({"llm_model": "qwen2.5:3b-instruct"})
    assert changed.llm_model == "qwen2.5:3b-instruct"
    assert settings.llm_model == "qwen2.5:7b-instruct"
    with pytest.raises(ValueError, match="not runtime-overridable"):
        settings.effective({"home": tmp_path / "elsewhere"})
    with pytest.raises(ValueError, match="unknown setting"):
        settings.effective({"nope": 1})


def test_effective_revalidates_values(tmp_path: Path) -> None:
    settings = Settings(home=tmp_path)
    with pytest.raises(ValidationError):
        settings.effective({"llm_temperature": 99.0})


def test_runtime_overridable_names_are_real_fields() -> None:
    assert "llm_model" in RUNTIME_OVERRIDABLE
    assert "home" not in RUNTIME_OVERRIDABLE
    for name in RUNTIME_OVERRIDABLE:
        assert name in Settings.model_fields


def test_get_settings_is_cached_and_env_aware(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CLINIC_HOME", str(tmp_path))
    first = get_settings()
    assert get_settings() is first
    get_settings.cache_clear()
    assert get_settings() is not first
