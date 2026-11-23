"""The Docker voice image must repeat the pinned voice lock exactly (T12, D9)."""

from __future__ import annotations

import json
import re
from importlib.resources import files
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _dockerfile() -> str:
    path = REPO_ROOT / "docker" / "tts" / "Dockerfile"
    assert path.is_file(), "docker/tts/Dockerfile is missing"
    return path.read_text(encoding="utf-8")


def _arg(name: str) -> str:
    match = re.search(rf"^ARG {re.escape(name)}=(\S+)$", _dockerfile(), flags=re.MULTILINE)
    assert match is not None, f"ARG {name} is missing from docker/tts/Dockerfile"
    return match.group(1)


def _lock() -> dict[str, object]:
    path = Path(str(files("clinic_voice_agent") / "resources/locks/voices.lock.json"))
    return json.loads(path.read_text(encoding="utf-8"))


def test_default_voice_matches_the_lock() -> None:
    lock = _lock()
    assert _arg("VOICE") == "es_ES-davefx-medium"
    assert _arg("VOICE") in lock["voices"]  # type: ignore[index]


def test_voice_revision_and_base_url_match_the_lock() -> None:
    lock = _lock()
    assert _arg("VOICE_REVISION") == lock["revision"]
    assert lock["revision"] in _arg("VOICE_BASE_URL")
    assert _arg("VOICE_BASE_URL").startswith(lock["base_url"])  # type: ignore[arg-type]


def test_every_voice_file_and_sha256_matches_the_lock() -> None:
    lock = _lock()
    voice = lock["voices"]["es_ES-davefx-medium"]  # type: ignore[index]
    by_extension = {Path(item["name"]).suffix: item for item in voice["files"]}  # type: ignore[index]
    assert _arg("VOICE_ONNX") == by_extension[".onnx"]["name"]
    assert _arg("VOICE_ONNX_SHA256") == by_extension[".onnx"]["sha256"]
    assert _arg("VOICE_JSON") == by_extension[".json"]["name"]
    assert _arg("VOICE_JSON_SHA256") == by_extension[".json"]["sha256"]
    assert _arg("VOICE_CARD") == "MODEL_CARD"
    assert _arg("VOICE_CARD_SHA256") == by_extension[""]["sha256"]


def test_base_image_is_pinned_by_digest() -> None:
    assert re.search(r"^FROM python:3\.12-slim-bookworm@sha256:[0-9a-f]{64}$", _dockerfile(), re.M)


def test_piper_is_installed_at_the_pinned_version_in_the_image() -> None:
    assert 'pip install --no-cache-dir "piper-tts[http]==1.8.0"' in _dockerfile()
    assert "piper.http_server" in (REPO_ROOT / "docker" / "tts" / "entrypoint.sh").read_text(
        encoding="utf-8"
    )


def test_entrypoint_verifies_checksums_before_starting() -> None:
    entrypoint = (REPO_ROOT / "docker" / "tts" / "entrypoint.sh").read_text(encoding="utf-8")
    assert "sha256sum -c" in entrypoint
    assert "exec python -m piper.http_server" in entrypoint
