"""Typed application settings (D25, S51).

Every field is documented with a ``description`` because
``docs/CONFIGURATION.md`` is generated from this model and a test fails when the
document drifts. Environment variables use the ``CLINIC_`` prefix; the product
never reads a ``.env`` file.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import platformdirs
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SttModel = Literal["tiny", "base", "small", "medium", "large-v3-turbo"]

DEFAULT_APP_DIR = "agente-llamadas-clinica"

MIN_END_SILENCE_MS = 200

#: Settings the operator UI / API may change at runtime (D25). Everything else
#: requires a restart and is therefore rejected by :meth:`Settings.effective`.
RUNTIME_OVERRIDABLE: tuple[str, ...] = (
    "llm_provider",
    "llm_model",
    "llm_temperature",
    "embed_provider",
    "embed_model",
    "stt_model",
    "tts_voice",
    "tts_speaker_id",
    "tts_length_scale",
    "recording_enabled",
    "recording_retention_days",
    "barge_in",
    "vad_threshold",
    "end_silence_ms",
    "no_speech_timeout_s",
    "max_call_s",
    "approval_wait_s",
)


def _default_home() -> Path:
    return Path(platformdirs.user_data_dir(DEFAULT_APP_DIR))


class Settings(BaseSettings):
    """Effective configuration of the voice agent, built from env vars."""

    model_config = SettingsConfigDict(
        env_prefix="CLINIC_",
        env_file=None,
        extra="ignore",
        case_sensitive=False,
        validate_default=True,
    )

    # --- paths and process -------------------------------------------------
    home: Path = Field(
        default_factory=_default_home,
        description="Data directory holding the database, models, voices and recordings.",
    )
    synthetic_data: bool = Field(
        default=True,
        description="Allow reserved-province (28) synthetic cédulas; disable in production.",
    )
    demo: bool = Field(
        default=False,
        description="Use the fixed demo clock (2026-12-01 09:00 America/Guayaquil).",
    )
    host: str = Field(default="127.0.0.1", description="Bind address of the API and UI.")
    port: int = Field(default=22005, ge=1, le=65535, description="Bind port of the API and UI.")
    log_level: str = Field(default="INFO", description="Minimum structured log level.")
    log_format: Literal["auto", "json", "console"] = Field(
        default="auto",
        description="Log renderer: JSON when piped or forced, pretty console on a TTY.",
    )

    # --- LLM ---------------------------------------------------------------
    llm_provider: Literal["ollama", "openai", "fake"] = Field(
        default="ollama", description="Chat model provider."
    )
    llm_model: str = Field(
        default="qwen2.5:7b-instruct", description="Ollama chat model tag used by default."
    )
    ollama_url: str = Field(
        default="http://127.0.0.1:11434", description="Base URL of the local Ollama server."
    )
    llm_temperature: float = Field(
        default=0.2, ge=0.0, le=2.0, description="Sampling temperature of the chat model."
    )
    llm_num_ctx: int = Field(
        default=8192, gt=0, description="Context window requested from Ollama."
    )
    llm_timeout_s: float = Field(
        default=60.0, gt=0, description="HTTP timeout for chat model requests, in seconds."
    )
    llm_script: Path | None = Field(
        default=None,
        description="YAML script consumed by the deterministic fake chat model.",
    )
    fake_llm_delay_s: float = Field(
        default=0.0,
        ge=0.0,
        le=0.25,
        description=(
            "Per-word delay of the fake chat model; the demo uses a small value so "
            "traces show realistic span durations."
        ),
    )
    openai_model: str | None = Field(
        default=None, description="OpenAI model name; required when llm_provider is openai."
    )

    # --- embeddings --------------------------------------------------------
    embed_provider: Literal["ollama", "openai", "fake"] = Field(
        default="ollama", description="Embedding provider."
    )
    embed_model: str = Field(default="bge-m3", description="Embedding model tag (1024 dimensions).")
    embed_dim: int = Field(
        default=1024, gt=0, description="Dimension of the embedding vectors used by the index."
    )

    # --- STT ---------------------------------------------------------------
    stt_provider: Literal["faster-whisper", "fake"] = Field(
        default="faster-whisper", description="Speech-to-text provider."
    )
    stt_model: SttModel = Field(
        default="small", description="Whisper model size downloaded on first use."
    )
    stt_device: Literal["auto", "cpu", "cuda"] = Field(
        default="auto", description="Inference device; auto prefers CUDA when available."
    )
    stt_compute: Literal["auto", "int8", "float16", "float32"] = Field(
        default="auto", description="Compute type; auto uses int8 on CPU and float16 on CUDA."
    )
    stt_cpu_threads: int = Field(
        default=0, ge=0, description="CPU threads for Whisper; 0 lets the library decide."
    )
    stt_script: Path | None = Field(
        default=None, description="Optional transcript script used by the fake STT adapter."
    )

    # --- TTS ---------------------------------------------------------------
    tts_engine: Literal["piper-http", "fake"] = Field(
        default="piper-http", description="Text-to-speech engine; Piper runs as an HTTP sidecar."
    )
    tts_url: str = Field(
        default="http://127.0.0.1:22030", description="Base URL of the Piper HTTP sidecar."
    )
    tts_voice: str = Field(
        default="es_ES-davefx-medium", description="Piper voice name used for agent speech."
    )
    tts_speaker_id: int | None = Field(
        default=None, description="Optional multi-speaker voice id (sharvard M=0, F=1)."
    )
    tts_length_scale: float = Field(
        default=1.0, gt=0, description="Piper speed factor; 1.0 is the voice default."
    )
    tts_manage: bool = Field(
        default=True, description="Let serve start and stop the local Piper sidecar."
    )

    # --- turn taking (D11) -------------------------------------------------
    vad_threshold: float = Field(
        default=0.5, ge=0.0, le=1.0, description="Speech probability that opens a caller turn."
    )
    vad_neg_threshold: float = Field(
        default=0.35, ge=0.0, le=1.0, description="Speech probability that closes a caller turn."
    )
    min_speech_ms: int = Field(
        default=192, gt=0, description="Consecutive speech required to open a turn."
    )
    pre_roll_ms: int = Field(
        default=320, ge=0, description="Audio kept before the first speech window."
    )
    end_silence_ms: int = Field(
        default=700, ge=200, description="Silence that ends a normal caller turn."
    )
    end_silence_digits_ms: int = Field(
        default=1500, ge=200, description="Silence that ends a digit-by-digit (DTMF/identity) turn."
    )
    max_utterance_ms: int = Field(
        default=20000, gt=0, description="Hard limit of a single caller utterance."
    )
    barge_in: bool = Field(
        default=True, description="Allow the caller to interrupt agent playback."
    )
    barge_in_threshold: float = Field(
        default=0.7, ge=0.0, le=1.0, description="Speech probability that triggers barge-in."
    )
    barge_in_min_ms: int = Field(
        default=288, gt=0, description="Consecutive speech required to trigger barge-in."
    )
    no_speech_timeout_s: int = Field(
        default=8, gt=0, description="Silence after the agent speaks before a reprompt."
    )
    no_speech_timeout_digits_s: int = Field(
        default=12, gt=0, description="Silence timeout while the identity flow expects digits."
    )
    max_reprompts: int = Field(
        default=2, ge=0, description="Reprompts before hanging up for silence."
    )
    max_call_s: int = Field(default=600, gt=0, description="Maximum call duration, in seconds.")
    approval_wait_s: int = Field(
        default=60, gt=0, description="How long a caller waits for a human approval, in seconds."
    )

    # --- recording ---------------------------------------------------------
    recording_enabled: bool = Field(
        default=False, description="Record calls (off by default; requires spoken consent)."
    )
    recording_retention_days: int = Field(
        default=30, ge=0, description="Days a recording is kept before `recordings purge`."
    )

    # --- SIP / Asterisk ----------------------------------------------------
    sip_enabled: bool = Field(
        default=False, description="Start the AudioSocket listener for Asterisk calls."
    )
    audiosocket_host: str = Field(
        default="0.0.0.0",  # noqa: S104 - Asterisk reaches the host listener on the LAN
        description="Bind address of the AudioSocket TCP listener.",
    )
    audiosocket_port: int = Field(
        default=22040, ge=1, le=65535, description="TCP port of the AudioSocket listener."
    )
    audiosocket_allow: str = Field(
        default="127.0.0.0/8,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16",
        description="Comma-separated peer networks allowed to open an AudioSocket connection.",
    )
    ami_host: str = Field(default="127.0.0.1", description="Asterisk AMI host.")
    ami_port: int = Field(default=22050, ge=1, le=65535, description="Asterisk AMI port.")
    ami_user: str = Field(default="clinic", description="Asterisk AMI user.")
    ami_secret: SecretStr | None = Field(
        default=None, description="Asterisk AMI secret (secret file or env only, never logged)."
    )
    sip_operator_extension: int = Field(
        default=300, gt=0, description="Extension that receives human handoffs."
    )

    # --- Twilio ------------------------------------------------------------
    twilio_enabled: bool = Field(
        default=False, description="Expose the Twilio Media Streams WebSocket adapter."
    )
    twilio_stream_token: SecretStr | None = Field(
        default=None, description="Shared secret in the Twilio WebSocket path."
    )
    twilio_public_url: str | None = Field(
        default=None, description="Public wss URL used to validate X-Twilio-Signature."
    )

    # --- security ----------------------------------------------------------
    session_ttl_h: int = Field(default=12, gt=0, description="Operator session lifetime, in hours.")
    login_max_attempts: int = Field(
        default=5, gt=0, description="Failed logins allowed per window per (ip, username)."
    )
    login_window_s: int = Field(
        default=300, gt=0, description="Login rate-limit window, in seconds."
    )
    allowed_origins: str = Field(
        default="", description="Comma-separated extra origins allowed for WebSockets/CORS."
    )
    identity_salt: SecretStr | None = Field(
        default=None,
        description="Salt used to hash cédulas in identity_attempts (generated once into secrets).",
    )

    @field_validator("log_level")
    @classmethod
    def _normalise_log_level(cls, value: str) -> str:
        level = value.strip().upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("log_level must be DEBUG, INFO, WARNING, ERROR or CRITICAL")
        return level

    @model_validator(mode="after")
    def _cross_field_rules(self) -> Settings:
        if self.llm_provider == "openai" and not (self.openai_model or "").strip():
            raise ValueError("openai_model is required when llm_provider is openai")
        if self.end_silence_ms < MIN_END_SILENCE_MS:
            raise ValueError(f"end_silence_ms must be at least {MIN_END_SILENCE_MS}")
        return self

    # --- derived paths -----------------------------------------------------
    @property
    def data_dir(self) -> Path:
        """Return ``home``, creating it on first access."""
        self.home.mkdir(parents=True, exist_ok=True)
        return self.home

    @property
    def db_path(self) -> Path:
        return self.data_dir / "clinic.db"

    @property
    def checkpoints_path(self) -> Path:
        return self.data_dir / "checkpoints.db"

    @property
    def models_dir(self) -> Path:
        path = self.data_dir / "models"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def voices_dir(self) -> Path:
        path = self.data_dir / "voices"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def recordings_dir(self) -> Path:
        path = self.data_dir / "recordings"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def secrets_path(self) -> Path:
        return self.data_dir / "secrets.json"

    def effective(self, overrides: dict[str, Any]) -> Settings:
        """Return a copy with validated runtime overrides (D25)."""
        unknown = sorted(set(overrides) - set(type(self).model_fields))
        if unknown:
            raise ValueError(f"unknown setting(s): {', '.join(unknown)}")
        rejected = sorted(set(overrides) - set(RUNTIME_OVERRIDABLE))
        if rejected:
            raise ValueError(f"not runtime-overridable: {', '.join(rejected)}")
        merged = {**self.model_dump(), **overrides}
        return Settings.model_validate(merged)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings instance (clear the cache in tests)."""
    return Settings()
