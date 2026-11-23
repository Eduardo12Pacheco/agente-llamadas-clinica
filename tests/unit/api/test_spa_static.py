"""SPA static serving: existing files, client routes and traversal (T17, A2.5)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from clinic_voice_agent.adapters.api import app as app_module
from tests.unit.api.conftest import build_harness

INDEX = (
    '<!doctype html><html lang="es"><head><meta charset="utf-8">'
    '<script src="/theme-init.js"></script></head>'
    '<body><div id="root"></div></body></html>'
)
THEME_INIT = '(function(){document.documentElement.setAttribute("data-theme","light");})();'


def _static_tree(tmp_path: Path) -> Path:
    root = tmp_path / "static"
    root.mkdir()
    (root / "index.html").write_text(INDEX, encoding="utf-8")
    (root / "theme-init.js").write_text(THEME_INIT, encoding="utf-8")
    (tmp_path / "secret.txt").write_text("nope", encoding="utf-8")
    return root


@pytest.fixture
def spa_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    root = _static_tree(tmp_path)
    monkeypatch.setattr(app_module, "static_dir", lambda: root)
    harness = build_harness(tmp_path)
    try:
        yield harness
    finally:
        harness.client.__exit__(None, None, None)


def test_existing_file_is_served_before_the_index(spa_api) -> None:
    response = spa_api.client.get("/theme-init.js")
    assert response.status_code == 200
    assert "javascript" in response.headers["content-type"]
    assert response.text == THEME_INIT


def test_head_request_for_a_static_file_is_supported(spa_api) -> None:
    response = spa_api.client.head("/theme-init.js")
    assert response.status_code == 200
    assert "javascript" in response.headers["content-type"]


def test_client_route_falls_back_to_index(spa_api) -> None:
    response = spa_api.client.get("/llamadas/1")
    assert response.status_code == 200
    assert 'id="root"' in response.text


def test_api_prefix_is_not_shadowed(spa_api) -> None:
    assert spa_api.client.get("/api/v1/health").status_code == 200
    assert spa_api.client.get("/api/does-not-exist").status_code == 404


@pytest.mark.parametrize("path", ["/..%2fsecret.txt", "/%2e%2e/secret.txt"])
def test_traversal_escapes_are_rejected(spa_api, path: str) -> None:
    response = spa_api.client.get(path)
    assert response.status_code == 404
    assert response.text != "nope"


def test_index_has_no_inline_scripts() -> None:
    inline = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>", re.IGNORECASE)
    source_index = Path("ui/index.html")
    assert source_index.is_file()
    assert inline.search(source_index.read_text(encoding="utf-8")) is None
    built = app_module.static_dir() / "index.html"
    if built.is_file():
        assert inline.search(built.read_text(encoding="utf-8")) is None
