"""Extensible environment checks behind ``clinic-voice doctor`` (T10, S2)."""

from __future__ import annotations

import asyncio
import json
import platform
import socket
import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from clinic_voice_agent.adapters.audio.silero_vad import MODEL_SHA256, MODEL_SIZE
from clinic_voice_agent.adapters.cli.render import console, doctor_table
from clinic_voice_agent.adapters.persistence.db import make_engine, try_load_vec, upgrade_to_head
from clinic_voice_agent.bootstrap import build_chat_model, resource_kb_root
from clinic_voice_agent.config import Settings

OK = "ok"
WARN = "warn"
FAIL = "fail"
SKIP = "skip"


@dataclass(frozen=True, slots=True)
class CheckResult:
    """One doctor check outcome."""

    name: str
    status: str
    detail: str
    required: bool = False
    network: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "detail": self.detail,
            "required": self.required,
            "network": self.network,
        }


CheckFunction = Callable[[Settings, bool], CheckResult]


@dataclass(frozen=True, slots=True)
class RegisteredCheck:
    """A named check function and its metadata."""

    name: str
    function: CheckFunction
    required: bool
    network: bool


_REGISTRY: list[RegisteredCheck] = []


def register_check(
    name: str, *, required: bool = False, network: bool = False
) -> Callable[[CheckFunction], CheckFunction]:
    """Register one doctor check; later tasks add VAD/STT/TTS/SIP checks."""

    def decorator(function: CheckFunction) -> CheckFunction:
        _REGISTRY.append(
            RegisteredCheck(name=name, function=function, required=required, network=network)
        )
        return function

    return decorator


def registered_names() -> tuple[str, ...]:
    """Names in registration order (used by tests and later tasks)."""
    return tuple(check.name for check in _REGISTRY)


@register_check("python", required=True)
def _check_python(settings: Settings, offline: bool) -> CheckResult:
    del settings, offline
    version = platform.python_version()
    status = OK if sys.version_info[:2] == (3, 12) else FAIL
    return CheckResult(
        "python",
        status,
        f"Python {version} on {platform.system()} {platform.machine()}",
        required=True,
    )


@register_check("data_dir", required=True)
def _check_data_dir(settings: Settings, offline: bool) -> CheckResult:
    del offline
    try:
        path = settings.data_dir
        probe = path / ".doctor-write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as error:
        return CheckResult("data_dir", FAIL, f"not writable: {error}", required=True)
    return CheckResult("data_dir", OK, f"writable data directory ({path.name})", required=True)


@register_check("database")
def _check_database(settings: Settings, offline: bool) -> CheckResult:
    del offline
    try:
        upgrade_to_head(settings.data_dir)
        make_engine(settings.data_dir).dispose()
    except Exception as error:
        return CheckResult("database", FAIL, f"migrations failed: {error}")
    return CheckResult("database", OK, "SQLite schema at head")


@register_check("sqlite_vec")
def _check_sqlite_vec(settings: Settings, offline: bool) -> CheckResult:
    del offline
    try:
        import sqlite3  # noqa: PLC0415

        raw = sqlite3.connect(":memory:")
        try:
            enabled = try_load_vec(raw)
        finally:
            raw.close()
    except Exception as error:
        return CheckResult("sqlite_vec", WARN, f"not loadable: {error}")
    if enabled:
        return CheckResult(
            "sqlite_vec", OK, "sqlite-vec extension loads (hybrid retrieval enabled)"
        )
    return CheckResult("sqlite_vec", WARN, "sqlite-vec unavailable: FTS5 only")


@register_check("llm", network=True)
def _check_llm(settings: Settings, offline: bool) -> CheckResult:
    if offline:
        return CheckResult("llm", SKIP, "skipped by --offline", network=True)
    if settings.llm_provider == "fake":
        return CheckResult("llm", OK, "deterministic fake model", network=True)
    try:
        model = build_chat_model(settings)
        status = asyncio.run(model.healthcheck())
    except Exception as error:
        return CheckResult("llm", FAIL, f"provider error: {error}", network=True)
    if status.ok:
        return CheckResult(
            "llm",
            OK,
            f"{model.describe().provider} · {model.describe().model}",
            network=True,
        )
    return CheckResult("llm", FAIL, status.detail or "model unavailable", network=True)


@register_check("vad_model")
def _check_vad_model(settings: Settings, offline: bool) -> CheckResult:
    del settings, offline
    path = resource_kb_root() / "models" / "silero_vad.onnx"
    try:
        size = path.stat().st_size
    except OSError:
        return CheckResult("vad_model", FAIL, "Silero VAD model missing")
    if size != MODEL_SIZE:
        return CheckResult("vad_model", FAIL, f"size {size} != {MODEL_SIZE}")
    import hashlib  # noqa: PLC0415 - only needed by this check

    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != MODEL_SHA256:
        return CheckResult("vad_model", FAIL, "Silero VAD SHA-256 mismatch")
    return CheckResult("vad_model", OK, f"Silero VAD v6.2.3 verified ({size} bytes)")


@register_check("stt_model", network=True)
def _check_stt_model(settings: Settings, offline: bool) -> CheckResult:
    del offline
    if settings.stt_provider == "fake":
        return CheckResult("stt_model", OK, "deterministic scripted STT", network=True)
    from clinic_voice_agent.adapters.audio.faster_whisper_stt import _cuda_device_count  # noqa: PLC0415
    from clinic_voice_agent.adapters.audio.model_store import ModelStore  # noqa: PLC0415

    device = settings.stt_device
    if device == "auto":
        device = "cuda" if _cuda_device_count() > 0 else "cpu"
    store = ModelStore.bundled(settings.home)
    if not store.verify("stt", settings.stt_model):
        return CheckResult(
            "stt_model",
            FAIL,
            f"{settings.stt_model} not downloaded (run `clinic-voice voice download stt "
            f"{settings.stt_model}`)",
            network=True,
        )
    return CheckResult(
        "stt_model", OK, f"{settings.stt_model} verified · device {device}", network=True
    )


@register_check("tts", network=True)
def _check_tts(settings: Settings, offline: bool) -> CheckResult:
    del offline
    if settings.tts_engine == "fake":
        return CheckResult("tts", OK, "deterministic fake TTS", network=True)
    from clinic_voice_agent.adapters.audio.model_store import ModelStore  # noqa: PLC0415
    from clinic_voice_agent.adapters.audio.piper_http_tts import PiperHttpTts  # noqa: PLC0415

    voice_ok = ModelStore.bundled(settings.home).verify("voice", settings.tts_voice)
    adapter = PiperHttpTts(
        base_url=settings.tts_url,
        voice=settings.tts_voice,
        speaker_id=settings.tts_speaker_id,
        length_scale=settings.tts_length_scale,
    )
    status = asyncio.run(adapter.healthcheck())
    detail = f"{settings.tts_voice} · {status.detail}"
    if not voice_ok:
        return CheckResult(
            "tts",
            FAIL,
            f"voice {settings.tts_voice} not downloaded; {detail}",
            network=True,
        )
    return CheckResult("tts", OK if status.ok else FAIL, detail, network=True)


@register_check("ports")
def _check_ports(settings: Settings, offline: bool) -> CheckResult:
    del offline
    busy: list[str] = []
    for port in (settings.port, settings.audiosocket_port):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            busy.append(str(port))
        finally:
            sock.close()
    if busy:
        return CheckResult("ports", WARN, f"in use: {', '.join(busy)}")
    return CheckResult("ports", OK, f"{settings.port} and {settings.audiosocket_port} free")


@register_check("settings")
def _check_settings(settings: Settings, offline: bool) -> CheckResult:
    del offline
    return CheckResult(
        "settings",
        OK,
        f"llm={settings.llm_provider}/{settings.llm_model} "
        f"stt={settings.stt_model} tts={settings.tts_voice}",
    )


def run_checks(settings: Settings, *, offline: bool) -> list[CheckResult]:
    """Execute every registered check, honouring ``--offline``."""
    results: list[CheckResult] = []
    for check in _REGISTRY:
        if offline and check.network:
            results.append(
                CheckResult(
                    check.name,
                    SKIP,
                    "skipped by --offline",
                    required=check.required,
                    network=True,
                )
            )
            continue
        try:
            result = check.function(settings, offline)
        except Exception as error:
            result = CheckResult(
                check.name,
                FAIL,
                f"unexpected error: {error}",
                required=check.required,
                network=check.network,
            )
        results.append(result)
    return results


def doctor_command(*, offline: bool = False, as_json: bool = False) -> int:
    """Run the checks and return non-zero when a required one fails."""
    settings = Settings()
    results = run_checks(settings, offline=offline)
    ok = all(result.status != FAIL for result in results if result.required)
    if as_json:
        print(json.dumps({"ok": ok, "checks": [item.as_dict() for item in results]}))
    else:
        output = console()
        output.print(doctor_table([item.as_dict() for item in results]))
        output.print(f"Environment {'ok' if ok else 'has failures'}")
    return 0 if ok else 1


__all__ = [
    "CheckResult",
    "doctor_command",
    "register_check",
    "registered_names",
    "run_checks",
]
