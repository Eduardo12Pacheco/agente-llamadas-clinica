"""Auth, health, readiness and role-matrix tests (T14)."""

from __future__ import annotations

from pathlib import Path

from tests.unit.api.conftest import PASSWORD, build_harness


def test_health_and_ready(api) -> None:
    health = api.client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    ready = api.client.get("/api/v1/ready")
    assert ready.status_code == 200
    body = ready.json()
    assert body["ready"] is True
    assert body["db"] is True
    assert body["llm"]["ok"] is True
    assert body["stt"]["ok"] is True
    assert body["tts"]["ok"] is True


def test_ready_503_when_database_is_down(api) -> None:
    api.state.db_check = lambda: False
    response = api.client.get("/api/v1/ready")
    assert response.status_code == 503
    assert response.json()["db"] is False


def test_login_sets_httponly_lax_cookie(api) -> None:
    response = api.client.post(
        "/api/v1/auth/login", json={"username": "recepcion", "password": PASSWORD}
    )
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "recepcion"
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert "Path=/" in cookie


def test_login_rejects_bad_credentials(api) -> None:
    response = api.client.post(
        "/api/v1/auth/login", json={"username": "recepcion", "password": "wrong-password"}
    )
    assert response.status_code == 401


def test_login_is_rate_limited(tmp_path: Path) -> None:
    harness = build_harness(tmp_path)
    try:
        for _ in range(5):
            response = harness.client.post(
                "/api/v1/auth/login",
                json={"username": "recepcion", "password": "wrong-password"},
            )
            assert response.status_code == 401
        blocked = harness.client.post(
            "/api/v1/auth/login",
            json={"username": "recepcion", "password": PASSWORD},
        )
        assert blocked.status_code == 429
        assert int(blocked.headers["Retry-After"]) >= 1
    finally:
        harness.client.__exit__(None, None, None)


def test_csrf_is_required_on_unsafe_methods(api) -> None:
    token = api.login()
    missing = api.client.post("/api/v1/auth/logout")
    assert missing.status_code == 403
    ok = api.client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": token})
    assert ok.status_code == 204
    assert api.client.get("/api/v1/auth/me").status_code == 401


def test_me_returns_csrf_token(api) -> None:
    token = api.login("clinician")
    response = api.client.get("/api/v1/auth/me")
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "clinician"
    assert response.json()["csrf_token"] == token


def test_role_matrix_for_clinical_data(api) -> None:
    api.login("recepcion")
    forbidden = api.client.get("/api/v1/patients/P0001?include=clinical")
    assert forbidden.status_code == 403
    base = api.client.get("/api/v1/patients/P0001")
    assert base.status_code == 200
    assert base.json()["clinical"] is None
    assert "cedula" in base.json()

    api.login("clinician")
    allowed = api.client.get("/api/v1/patients/P0001?include=clinical")
    assert allowed.status_code == 200
    assert allowed.json()["clinical"]["allergies"]


def test_only_admin_can_change_settings(api) -> None:
    token = api.login("recepcion")
    denied = api.client.put(
        "/api/v1/settings",
        json={"values": {"stt_model": "base"}},
        headers={"X-CSRF-Token": token},
    )
    assert denied.status_code == 403
    admin_token = api.login("admin")
    allowed = api.client.put(
        "/api/v1/settings",
        json={"values": {"stt_model": "base"}},
        headers={"X-CSRF-Token": admin_token},
    )
    assert allowed.status_code == 200
    assert allowed.json()["values"]["stt_model"] == "base"


def test_settings_secret_is_write_only(api) -> None:
    token = api.login("admin")
    response = api.client.put(
        "/api/v1/settings/secrets/openai",
        json={"api_key": "sk-test-value-that-must-not-echo"},
        headers={"X-CSRF-Token": token},
    )
    assert response.status_code == 204
    settings = api.client.get("/api/v1/settings").json()
    assert settings["secrets"]["openai"]["configured"] is True
    assert "sk-test" not in str(settings)


def test_settings_rejects_non_runtime_fields(api) -> None:
    token = api.login("admin")
    response = api.client.put(
        "/api/v1/settings",
        json={"values": {"port": 1234}},
        headers={"X-CSRF-Token": token},
    )
    assert response.status_code == 422
