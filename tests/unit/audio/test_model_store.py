"""Checksum-verified model store (T12, S25/S26)."""

from __future__ import annotations

import hashlib
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from clinic_voice_agent.adapters.audio.model_store import (
    LockedFile,
    ModelIntegrityError,
    ModelStore,
    SttModel,
    VoiceModel,
)

PAYLOAD = b"hola ceibo synthetic model payload" * 40


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        name = self.path.lstrip("/")
        self.server.requests.append(name)  # type: ignore[attr-defined]
        data = self.server.payloads.get(name)  # type: ignore[attr-defined]
        if data is None:
            self.send_error(404)
            return
        range_header = self.headers.get("Range")
        if range_header and self.server.range_supported:  # type: ignore[attr-defined]
            start = int(range_header.split("=", 1)[1].split("-", 1)[0])
            body = data[start:]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
        else:
            body = data
            self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return None


class _Server:
    def __init__(self) -> None:
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.httpd.payloads = {"model.bin": PAYLOAD}  # type: ignore[attr-defined]
        self.httpd.requests = []  # type: ignore[attr-defined]
        self.httpd.range_supported = True  # type: ignore[attr-defined]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self) -> _Server:
        self.thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.httpd.server_address[1]}"

    @property
    def requests(self) -> list[str]:
        return self.httpd.requests  # type: ignore[attr-defined]

    def set_payload(self, name: str, data: bytes) -> None:
        self.httpd.payloads[name] = data  # type: ignore[attr-defined]

    def set_range_supported(self, value: bool) -> None:
        self.httpd.range_supported = value  # type: ignore[attr-defined]


def _locked_file(name: str, data: bytes) -> LockedFile:
    return LockedFile(name=name, size=len(data), sha256=hashlib.sha256(data).hexdigest())


def _stt_model(url: str, data: bytes = PAYLOAD) -> SttModel:
    return SttModel(
        name="tiny",
        repo="local/synthetic",
        revision="a" * 40,
        license="MIT",
        url=url,
        files=(_locked_file("model.bin", data),),
    )


def _store(tmp_path: Path, url: str, data: bytes = PAYLOAD) -> ModelStore:
    return ModelStore(tmp_path, stt_models={"tiny": _stt_model(url, data)})


def test_ensure_downloads_verifies_and_marks(tmp_path: Path) -> None:
    with _Server() as server:
        progress: list[tuple[int, int]] = []
        store = _store(tmp_path, server.url)
        path = store.ensure(
            "stt", "tiny", progress=lambda done, total: progress.append((done, total))
        )

        target = tmp_path / "models" / "stt" / ("tiny-" + "a" * 8) / "model.bin"
        assert path == target.parent
        assert target.read_bytes() == PAYLOAD
        assert (path / ".verified").is_file()
        assert store.verify("stt", "tiny") is True
        assert progress
        assert progress[-1] == (len(PAYLOAD), len(PAYLOAD))


def test_verified_model_is_never_downloaded_again(tmp_path: Path) -> None:
    with _Server() as server:
        store = _store(tmp_path, server.url)
        store.ensure("stt", "tiny")
        first_count = len(server.requests)
        again = store.ensure("stt", "tiny")
        assert again == store.path_for("stt", "tiny")
        assert len(server.requests) == first_count


def test_partial_download_resumes_with_a_range_request(tmp_path: Path) -> None:
    with _Server() as server:
        store = _store(tmp_path, server.url)
        target_dir = store.path_for("stt", "tiny")
        target_dir.mkdir(parents=True)
        part = target_dir / "model.bin.part"
        part.write_bytes(PAYLOAD[:17])

        store.ensure("stt", "tiny")

        assert not part.exists()
        assert (target_dir / "model.bin").read_bytes() == PAYLOAD
        assert server.requests == ["model.bin"]


def test_resume_falls_back_when_the_server_ignores_range(tmp_path: Path) -> None:
    with _Server() as server:
        server.set_range_supported(False)
        store = _store(tmp_path, server.url)
        target_dir = store.path_for("stt", "tiny")
        target_dir.mkdir(parents=True)
        (target_dir / "model.bin.part").write_bytes(PAYLOAD[:17])

        store.ensure("stt", "tiny")

        assert (target_dir / "model.bin").read_bytes() == PAYLOAD


def test_corrupt_download_raises_and_removes_the_partial_file(tmp_path: Path) -> None:
    with _Server() as server:
        server.set_payload("model.bin", b"x" * len(PAYLOAD))
        store = _store(tmp_path, server.url)
        with pytest.raises(ModelIntegrityError, match="SHA-256"):
            store.ensure("stt", "tiny")
        target_dir = store.path_for("stt", "tiny")
        assert not (target_dir / "model.bin").exists()
        assert not (target_dir / "model.bin.part").exists()
        assert not (target_dir / ".verified").exists()
        assert store.verify("stt", "tiny") is False


def test_wrong_size_is_rejected(tmp_path: Path) -> None:
    with _Server() as server:
        server.set_payload("model.bin", b"short")
        store = _store(tmp_path, server.url)
        with pytest.raises(ModelIntegrityError, match="size"):
            store.ensure("stt", "tiny")


def test_verify_recomputes_and_ensure_repairs_a_tampered_file(tmp_path: Path) -> None:
    with _Server() as server:
        store = _store(tmp_path, server.url)
        path = store.ensure("stt", "tiny")
        (path / "model.bin").write_bytes(b"x" * len(PAYLOAD))
        assert store.verify("stt", "tiny") is False

        store.ensure("stt", "tiny")

        assert store.verify("stt", "tiny") is True


def test_unknown_kind_and_name_are_rejected(tmp_path: Path) -> None:
    store = ModelStore(tmp_path)
    with pytest.raises(KeyError):
        store.ensure("stt", "missing")
    with pytest.raises(ValueError, match="kind"):
        store.ensure("image", "tiny")


def test_voice_layout_uses_the_voice_base_url(tmp_path: Path) -> None:
    data = b"voice"
    with _Server() as server:
        server.set_payload("es/es_ES/demo/medium/demo.onnx", data)
        voice = VoiceModel(
            name="demo",
            path="es/es_ES/demo/medium/",
            license="CC0",
            files=(_locked_file("demo.onnx", data),),
        )
        store = ModelStore(tmp_path, voices={"demo": voice}, voice_base_url=server.url + "/")
        path = store.ensure("voice", "demo")
        assert path == tmp_path / "voices" / "demo"
        assert (path / "demo.onnx").read_bytes() == data
        assert store.verify("voice", "demo") is True


def test_bundled_locks_cover_the_documented_models_and_voices(tmp_path: Path) -> None:
    store = ModelStore.bundled(tmp_path)
    assert set(store.stt_model_names) == {"tiny", "base", "small", "medium", "large-v3-turbo"}
    assert set(store.voice_names) == {"es_ES-davefx-medium", "es_ES-sharvard-medium"}
    assert store.stt_models["medium"].revision == "08e178d48790749d25932bbc082711ddcfdfbc4f"
    assert store.voices["es_ES-davefx-medium"].sample_rate == 22050
