"""Policy inventory, privacy erase and admin seed routes (T19, S44)."""

from __future__ import annotations

from sqlalchemy import select

from clinic_voice_agent.adapters.persistence.db import session_scope
from clinic_voice_agent.adapters.persistence.models import AuditEventRow
from tests.unit.api.conftest import PASSWORD


def _login(api, username: str) -> str:
    response = api.client.post(
        "/api/v1/auth/login", json={"username": username, "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    return str(response.json()["csrf_token"])


def test_policy_tools_returns_the_catalog(api) -> None:
    _login(api, "recepcion")
    response = api.client.get("/api/v1/policy/tools")
    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == 13
    by_name = {row["tool"]: row for row in rows}
    assert by_name["cancel_appointment"]["approval"] is True
    assert by_name["cancel_appointment"]["readback"] is True
    assert by_name["get_price"]["requires_verified"] is False
    assert by_name["book_appointment"]["requires_verified"] is True
    assert by_name["report_emergency"]["risk"] == "priority"
    assert all("result_tags" not in row for row in rows)


def test_privacy_erase_requires_admin_and_exact_patient(api) -> None:
    _login(api, "recepcion")
    forbidden = api.client.post("/api/v1/privacy/erase/P0001")
    assert forbidden.status_code == 403

    token = _login(api, "admin")
    missing = api.client.post("/api/v1/privacy/erase/P9999", headers={"X-CSRF-Token": token})
    assert missing.status_code == 404

    erased = api.client.post("/api/v1/privacy/erase/P0001", headers={"X-CSRF-Token": token})
    assert erased.status_code == 200
    assert erased.json()["patient_id"] == "P0001"
    patient = api.state.services.patients.get("P0001")
    assert patient is not None
    assert patient.erased_at is not None
    assert patient.full_name.startswith("Paciente")
    with session_scope(api.engine) as session:
        events = [
            row.event for row in session.scalars(select(AuditEventRow).order_by(AuditEventRow.seq))
        ]
    assert "privacy.erased" in events
    assert api.state.services.audit.verify().ok


def test_privacy_erase_requires_csrf(api) -> None:
    _login(api, "admin")
    response = api.client.post("/api/v1/privacy/erase/P0002")
    assert response.status_code == 403


def test_admin_seed_is_admin_only_and_audited(api) -> None:
    _login(api, "clinician")
    assert api.client.post("/api/v1/admin/seed").status_code == 403

    token = _login(api, "admin")
    response = api.client.post("/api/v1/admin/seed", headers={"X-CSRF-Token": token})
    assert response.status_code == 200
    body = response.json()
    assert body["patients"] == 60
    assert body["appointments"] == 90
    with session_scope(api.engine) as session:
        events = [
            row.event for row in session.scalars(select(AuditEventRow).order_by(AuditEventRow.seq))
        ]
    assert "data.seeded" in events
