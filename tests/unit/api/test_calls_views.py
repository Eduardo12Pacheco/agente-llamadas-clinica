"""Call list/detail agreement, identity rule and blocked-tool catalogue (T31)."""

from __future__ import annotations

from datetime import timedelta

from clinic_voice_agent.domain.policy.tools import TOOL_CATALOG

IDENTITY_GATED = [name for name, spec in TOOL_CATALOG.items() if spec.requires_verified]


def _unverified_call(api, call_id: str, *, caller_label: str = "browser") -> str:
    services = api.state.services
    services.calls.start(
        call_id=call_id,
        channel="browser",
        caller_label=caller_label,
        now=api.clock.now() - timedelta(seconds=30),
    )
    services.calls.append_turn(
        call_id=call_id,
        idx=0,
        role="caller",
        source="speech",
        text="Quiero revisar mis próximas citas.",
        started_ms=0,
        ended_ms=2_100,
    )
    services.calls.append_turn(
        call_id=call_id,
        idx=1,
        role="agent",
        source="text",
        text="¿Me confirma su cédula, por favor?",
        started_ms=2_100,
        ended_ms=4_000,
    )
    # A bare confirmation is not a useful row preview (LP-5).
    services.calls.append_turn(
        call_id=call_id,
        idx=2,
        role="caller",
        source="speech",
        text="sí",
        started_ms=4_000,
        ended_ms=4_400,
    )
    services.calls_repo.update(call_id, patient_id="P0001")
    return call_id


def test_list_and_detail_agree_on_duration_identity_and_preview(api) -> None:
    call_id = _unverified_call(api, "CALL-T31-1")
    api.login()

    row = api.client.get(f"/api/v1/calls?q={call_id}").json()[0]
    detail = api.client.get(f"/api/v1/calls/{call_id}").json()

    # Same duration source and formatter; the active call is 30 s old. Both
    # endpoints compute it from the server clock, so allow one clock tick.
    assert abs(row["duration_ms"] - detail["duration_ms"]) < 500
    assert 29_000 <= row["duration_ms"] <= 31_000
    # An unverified caller is unknown on both surfaces, even if a patient row
    # was attached optimistically by the booking flow.
    assert row["patient_name"] is None
    assert detail["patient_name"] is None
    assert row["verified"] is False
    assert detail["verified"] is False
    # The row preview is the last meaningful utterance, never a bare "sí".
    assert row["last_text"] == "¿Me confirma su cédula, por favor?"


def test_unverified_call_exposes_every_identity_gated_tool(api) -> None:
    call_id = _unverified_call(api, "CALL-T31-2")
    api.login()
    body = api.client.get(f"/api/v1/calls/{call_id}").json()
    blocked = {item["tool"]: item for item in body["identity"]["blocked_tools"]}
    assert list(blocked) == IDENTITY_GATED
    assert all(item["reason"] == "requires_identity" for item in blocked.values())
    assert all(item["attempted"] is False for item in blocked.values())


def test_blocked_tools_mark_the_attempted_one(api, call_row) -> None:
    chain = [
        {"step": "guard", "status": "ok", "kinds": []},
        {"step": "identity", "status": "required"},
        {
            "step": "tool",
            "tool": "get_my_appointments",
            "status": "needs_identity",
            "executed": False,
        },
        {"step": "output", "status": "ok"},
    ]
    call_id = call_row("CALL-T31-3", decisions=chain)
    api.login()
    blocked = {
        item["tool"]: item
        for item in api.client.get(f"/api/v1/calls/{call_id}").json()["identity"]["blocked_tools"]
    }
    assert list(blocked) == IDENTITY_GATED
    assert blocked["get_my_appointments"]["attempted"] is True
    assert sum(1 for item in blocked.values() if item["attempted"]) == 1


def test_verified_call_has_no_blocked_tools(api, call_row) -> None:
    call_id = call_row("CALL-T31-4")
    api.state.services.calls.mark_verified(call_id, patient_id="P0001")
    api.login()
    body = api.client.get(f"/api/v1/calls/{call_id}").json()
    assert body["identity"]["blocked_tools"] == []
    assert body["patient_name"] == api.state.services.patients.get("P0001").full_name


def test_caller_hint_uses_the_patient_phone_match(api) -> None:
    phone = api.state.services.patients.get("P0001").phone
    matched = _unverified_call(api, "CALL-T31-5", caller_label=phone)
    mismatched = _unverified_call(api, "CALL-T31-6", caller_label="+593 99 000 1999")
    unavailable = _unverified_call(api, "CALL-T31-7", caller_label="browser")
    api.login()
    rows = {row["id"]: row for row in api.client.get("/api/v1/calls?limit=50").json()}
    assert rows[matched]["caller_hint"] == "phone_match"
    assert rows[mismatched]["caller_hint"] == "phone_mismatch"
    assert rows[unavailable]["caller_hint"] == "phone_unavailable"
    detail = api.client.get(f"/api/v1/calls/{matched}").json()
    assert detail["caller_hint"] == "phone_match"
    assert detail["caller_label"] == phone
