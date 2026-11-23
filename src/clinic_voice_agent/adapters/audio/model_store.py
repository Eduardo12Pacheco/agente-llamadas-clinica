"""Checksum-verified model and voice store (T12, S25/S26).

Downloads are pinned by revision, size and SHA-256 in the two lock files under
``resources/locks``. A file is written to ``*.part`` first (resuming with an
HTTP ``Range`` request when possible), verified and only then renamed. Voice
directories keep the layout Piper expects, so the sidecar can read them
directly with ``--data-dir``.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Any, Literal

import httpx

ModelKind = Literal["stt", "voice"]
ProgressCallback = Callable[[int, int], None]

STT_BASE_URL = "https://huggingface.co"
_CHUNK_SIZE = 1024 * 256
_BYTES_PER_UNIT = 1024.0
_HTTP_TIMEOUT_S = 60.0


class ModelIntegrityError(RuntimeError):
    """A downloaded file does not match the pinned size or SHA-256."""


class ModelDownloadError(RuntimeError):
    """The model host could not serve a pinned file."""


@dataclass(frozen=True, slots=True)
class LockedFile:
    """One pinned file: name, byte size and SHA-256."""

    name: str
    size: int
    sha256: str


@dataclass(frozen=True, slots=True)
class SttModel:
    """A faster-whisper model pinned to a Hugging Face revision."""

    name: str
    repo: str
    revision: str
    license: str
    files: tuple[LockedFile, ...]
    url: str | None = None

    @property
    def base_url(self) -> str:
        if self.url is not None:
            return self.url.rstrip("/")
        return f"{STT_BASE_URL}/{self.repo}/resolve/{self.revision}"

    @property
    def total_size(self) -> int:
        return sum(item.size for item in self.files)


@dataclass(frozen=True, slots=True)
class VoiceModel:
    """A Piper voice pinned to a Hugging Face revision and relative path."""

    name: str
    path: str
    license: str
    files: tuple[LockedFile, ...]
    sample_rate: int = 22050
    speakers: int = 1

    @property
    def total_size(self) -> int:
        return sum(item.size for item in self.files)


def _files_from_json(raw: Any) -> tuple[LockedFile, ...]:
    return tuple(
        LockedFile(name=str(item["name"]), size=int(item["size"]), sha256=str(item["sha256"]))
        for item in raw
    )


def load_stt_models(payload: Mapping[str, Any]) -> dict[str, SttModel]:
    """Parse the ``stt-models.lock.json`` shape."""
    models = payload.get("models", {})
    result: dict[str, SttModel] = {}
    for name, item in models.items():
        result[str(name)] = SttModel(
            name=str(name),
            repo=str(item["repo"]),
            revision=str(item["revision"]),
            license=str(item.get("license", "")),
            files=_files_from_json(item["files"]),
        )
    return result


def load_voices(payload: Mapping[str, Any]) -> tuple[dict[str, VoiceModel], str]:
    """Parse the ``voices.lock.json`` shape and return voices plus base URL."""
    result: dict[str, VoiceModel] = {}
    for name, item in payload.get("voices", {}).items():
        result[str(name)] = VoiceModel(
            name=str(name),
            path=str(item["path"]),
            license=str(item.get("license", "")),
            files=_files_from_json(item["files"]),
            sample_rate=int(item.get("sample_rate", 22050)),
            speakers=int(item.get("speakers", 1)),
        )
    return result, str(payload.get("base_url", ""))


def human_size(size: int) -> str:
    """Render a byte count as a short human-readable string."""
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < _BYTES_PER_UNIT or unit == "GB":
            return f"{value:.1f} {unit}"
        value /= _BYTES_PER_UNIT
    return f"{value:.1f} GB"


def sha256_file(path: Path) -> str:
    """Return the hex SHA-256 of a file without loading it fully into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(_CHUNK_SIZE), b""):
            digest.update(block)
    return digest.hexdigest()


class ModelStore:
    """Download, verify and locate the pinned STT models and Piper voices."""

    def __init__(
        self,
        home: Path,
        *,
        stt_models: Mapping[str, SttModel] | None = None,
        voices: Mapping[str, VoiceModel] | None = None,
        voice_base_url: str | None = None,
        client_factory: Callable[[], httpx.Client] | None = None,
    ) -> None:
        self.home = home
        self._stt_models = dict(stt_models or {})
        self._voices = dict(voices or {})
        self._voice_base_url = voice_base_url or ""
        self._client_factory = client_factory or (
            lambda: httpx.Client(timeout=_HTTP_TIMEOUT_S, follow_redirects=True)
        )

    # --- construction ------------------------------------------------------
    @classmethod
    def bundled(cls, home: Path) -> ModelStore:
        """Build a store from the lock files shipped inside the package."""
        resource_root = files("clinic_voice_agent") / "resources/locks"
        stt_payload = json.loads((resource_root / "stt-models.lock.json").read_text("utf-8"))
        voice_payload = json.loads((resource_root / "voices.lock.json").read_text("utf-8"))
        voices, base_url = load_voices(voice_payload)
        return cls(
            home,
            stt_models=load_stt_models(stt_payload),
            voices=voices,
            voice_base_url=base_url,
        )

    # --- metadata ----------------------------------------------------------
    @property
    def stt_models(self) -> Mapping[str, SttModel]:
        return self._stt_models

    @property
    def voices(self) -> Mapping[str, VoiceModel]:
        return self._voices

    @property
    def stt_model_names(self) -> tuple[str, ...]:
        return tuple(self._stt_models)

    @property
    def voice_names(self) -> tuple[str, ...]:
        return tuple(self._voices)

    # --- paths and URLs ----------------------------------------------------
    def path_for(self, kind: ModelKind, name: str) -> Path:
        """Return the directory that holds ``name`` (without creating it)."""
        if kind == "stt":
            model = self._require_stt(name)
            return self.home / "models" / "stt" / f"{name}-{model.revision[:8]}"
        if kind == "voice":
            self._require_voice(name)
            return self.home / "voices" / name
        raise ValueError(f"unsupported model kind: {kind!r}")

    def url_for(self, kind: ModelKind, name: str, file_name: str) -> str:
        """Return the pinned download URL of one file."""
        if kind == "stt":
            model = self._require_stt(name)
            return f"{model.base_url}/{file_name}"
        if kind == "voice":
            voice = self._require_voice(name)
            base = self._voice_base_url.rstrip("/")
            return f"{base}/{voice.path}{file_name}"
        raise ValueError(f"unsupported model kind: {kind!r}")

    # --- public API --------------------------------------------------------
    def ensure(
        self,
        kind: ModelKind,
        name: str,
        progress: ProgressCallback | None = None,
    ) -> Path:
        """Download and verify ``name`` when needed and return its directory."""
        locked = self._locked_files(kind, name)
        target = self.path_for(kind, name)
        marker = target / ".verified"
        if marker.is_file() and self.verify(kind, name):
            return target

        target.mkdir(parents=True, exist_ok=True)
        marker.unlink(missing_ok=True)
        for item in locked:
            final = target / item.name
            if final.is_file() and self._file_ok(final, item):
                continue
            self._download(kind, name, item, final, progress)
        marker.write_text(json.dumps({"name": name, "kind": kind}), encoding="utf-8")
        return target

    def verify(self, kind: ModelKind, name: str) -> bool:
        """Recompute size and SHA-256 of every pinned file."""
        try:
            locked = self._locked_files(kind, name)
            target = self.path_for(kind, name)
        except (KeyError, ValueError):
            return False
        if not target.is_dir():
            return False
        return all(
            (target / item.name).is_file() and self._file_ok(target / item.name, item)
            for item in locked
        )

    def is_installed(self, kind: ModelKind, name: str) -> bool:
        """Alias for :meth:`verify` used by the CLI and doctor."""
        return self.verify(kind, name)

    # --- internals ---------------------------------------------------------
    def _locked_files(self, kind: ModelKind, name: str) -> tuple[LockedFile, ...]:
        if kind == "stt":
            return self._require_stt(name).files
        if kind == "voice":
            return self._require_voice(name).files
        raise ValueError(f"unsupported model kind: {kind!r}")

    def _require_stt(self, name: str) -> SttModel:
        if name not in self._stt_models:
            raise KeyError(f"unknown STT model: {name!r}")
        return self._stt_models[name]

    def _require_voice(self, name: str) -> VoiceModel:
        if name not in self._voices:
            raise KeyError(f"unknown voice: {name!r}")
        return self._voices[name]

    @staticmethod
    def _file_ok(path: Path, item: LockedFile) -> bool:
        return path.stat().st_size == item.size and sha256_file(path) == item.sha256

    def _download(
        self,
        kind: ModelKind,
        name: str,
        item: LockedFile,
        final: Path,
        progress: ProgressCallback | None,
    ) -> None:
        url = self.url_for(kind, name, item.name)
        part = final.with_name(final.name + ".part")
        offset = part.stat().st_size if part.is_file() else 0
        headers = {"Range": f"bytes={offset}-"} if offset else {}
        try:
            with (
                self._client_factory() as client,
                client.stream("GET", url, headers=headers) as response,
            ):
                if offset and response.status_code == httpx.codes.PARTIAL_CONTENT:
                    mode = "ab"
                elif response.status_code == httpx.codes.OK:
                    mode = "wb"
                    offset = 0
                else:
                    raise ModelDownloadError(
                        f"HTTP {response.status_code} while downloading {item.name}"
                    )
                done = offset
                total = max(item.size, done)
                with part.open(mode) as handle:
                    for block in response.iter_bytes(_CHUNK_SIZE):
                        handle.write(block)
                        done += len(block)
                        if progress is not None:
                            progress(min(done, total), item.size)
        except httpx.HTTPError as error:
            raise ModelDownloadError(f"download failed for {item.name}: {error}") from error

        if not part.is_file() or part.stat().st_size != item.size:
            size = part.stat().st_size if part.is_file() else 0
            part.unlink(missing_ok=True)
            raise ModelIntegrityError(
                f"size mismatch for {item.name}: expected {item.size} bytes, got {size}"
            )
        digest = sha256_file(part)
        if digest != item.sha256:
            part.unlink(missing_ok=True)
            raise ModelIntegrityError(
                f"SHA-256 mismatch for {item.name}: expected {item.sha256}, got {digest}"
            )
        os.replace(part, final)


__all__ = [
    "LockedFile",
    "ModelDownloadError",
    "ModelIntegrityError",
    "ModelKind",
    "ModelStore",
    "ProgressCallback",
    "SttModel",
    "VoiceModel",
    "human_size",
    "load_stt_models",
    "load_voices",
    "sha256_file",
]
