"""Documented route contracts and data endpoints (T14)."""

from __future__ import annotations

import time

from sqlalchemy import text

from clinic_voice_agent.adapters.api.routes import eval as eval_routes
from clinic_voice_agent.domain.models import TraceRecord
from clinic_voice_agent.domain.policy.tools import TOOL_CATALOG
from tests.unit.api.conftest import pending_approval

EXPECTED_PATHS = {
    "/api/v1/health",
    "/api/v1/ready",
    "/api/v1/auth/login",
    "/api/v1/auth/logout",
    "/api/v1/auth/me",
    "/api/v1/calls",
    "/api/v1/calls/{call_id}",
    "/api/v1/calls/{call_id}/recording",
    "/api/v1/calls/{call_id}/takeover",
    "/api/v1/calls/{call_id}/return-to-agent",
    "/api/v1/calls/{call_id}/hangup",
    "/api/v1/events",
    "/api/v1/approvals",
    "/api/v1/approvals/{approval_id}/decision",
    "/api/v1/appointments",
    "/api/v1/patients/{patient_id}",
    "/api/v1/audit",
    "/api/v1/audit/verify",
    "/api/v1/audit/export.csv",
    "/api/v1/traces",
    "/api/v1/traces/{trace_id}",
    "/api/v1/eval/latest",
    "/api/v1/eval/history",
    "/api/v1/eval/scenarios",
    "/api/v1/eval/run",
    "/api/v1/settings",
    "/api/v1/settings/secrets/openai",
    "/api/v1/settings/test-llm",
    "/api/v1/settings/stt/download",
    "/api/v1/sip/status",
    "/api/v1/tts/preview",
    "/api/v1/sim/scenarios",
    "/api/v1/sim/scenarios/{scenario_id}/play",
    "/api/v1/policy/tools",
    "/api/v1/privacy/erase/{patient_id}",
    "/api/v1/admin/seed",
}


def test_openapi_contains_every_documented_path(api) -> None:
    schema = api.client.get("/api/v1/openapi.json").json()
    paths = set(schema["paths"])
    assert paths >= EXPECTED_PATHS
    assert len(paths) >= 25
    assert schema["info"]["title"] == "Clinic Voice API"


def test_calls_list_and_detail(api, call_row) -> None:
    call_id = call_row("CALL-1000")
    api.login()
    listing = api.client.get(f"/api/v1/calls?q={call_id}")
    assert listing.status_code == 200
    rows = listing.json()
    assert len(rows) == 1
    assert rows[0]["id"] == call_id
    assert rows[0]["last_text"] == "Con gusto, ¿cuál es su cédula?"
    assert rows[0]["latency_p50_ms"] == 900

    detail = api.client.get(f"/api/v1/calls/{call_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert [turn["role"] for turn in body["turns"]] == ["caller", "agent"]
    assert body["summary"]
    assert api.client.get("/api/v1/calls/UNKNOWN").status_code == 404


def test_call_detail_exposes_voice_visibility_fields(api, call_row) -> None:
    chain = [
        {"step": "guard", "status": "ok", "kinds": []},
        {"step": "intent", "value": "book"},
        {"step": "identity", "status": "verified"},
        {"step": "tool", "tool": "book_appointment", "status": "allow", "executed": True},
        {"step": "output", "status": "ok"},
    ]
    call_id = call_row("CALL-4000", decisions=chain)
    api.state.services.calls.mark_verified(call_id, patient_id="P0001")
    api.bus.emit("call.state", call_id, {"value": "speaking"})

    api.login()
    body = api.client.get(f"/api/v1/calls/{call_id}").json()

    assert body["state"] == "speaking"
    assert body["recording_available"] is False
    assert body["turns"][1]["started_ms"] == 1200
    assert body["turns"][1]["ended_ms"] == 2400
    assert body["turns"][1]["decisions"] == chain
    identity = body["identity"]
    assert identity["status"] == "verified"
    assert identity["attempts_left"] == 3
    assert identity["cedula_requested"] is True
    assert identity["cedula_collected"] is True
    assert identity["cedula_match"] is True
    assert identity["blocked_tools"] == []


def test_agent_turn_links_to_its_graph_run_trace(api, call_row) -> None:
    call_id = call_row("CALL-4300")
    trace = api.state.services.traces.add(
        TraceRecord(
            id=0,
            call_id=call_id,
            started_at=api.clock.now(),
            duration_ms=900,
            spans=(),
            tokens_in=12,
            tokens_out=34,
            model="scripted-fake",
            turn_idx=0,
        )
    )

    api.login()
    body = api.client.get(f"/api/v1/calls/{call_id}").json()
    assert body["turns"][1]["trace_id"] == trace.id
    assert body["turns"][1]["trace_turn"] == 0
    assert body["turns"][0]["trace_id"] is None


def test_unverified_call_exposes_the_verification_panel_data(api, call_row) -> None:
    chain = [
        {"step": "guard", "status": "ok", "kinds": []},
        {"step": "intent", "value": "appointments"},
        {"step": "identity", "status": "required"},
        {
            "step": "tool",
            "tool": "get_my_appointments",
            "status": "needs_identity",
            "executed": False,
        },
        {"step": "output", "status": "ok"},
    ]
    call_id = call_row("CALL-4100", decisions=chain)

    api.login()
    body = api.client.get(f"/api/v1/calls/{call_id}").json()
    identity = body["identity"]
    assert identity["status"] == "anonymous"
    assert identity["attempts_left"] == 3
    assert identity["cedula_requested"] is True
    assert identity["cedula_collected"] is False
    assert identity["cedula_match"] is None
    gated = [name for name, spec in TOOL_CATALOG.items() if spec.requires_verified]
    assert [item["tool"] for item in identity["blocked_tools"]] == gated
    assert all(item["reason"] == "requires_identity" for item in identity["blocked_tools"])
    attempted = {item["tool"] for item in identity["blocked_tools"] if item["attempted"]}
    assert attempted == {"get_my_appointments"}

    api.bus.emit(
        "identity.state",
        call_id,
        {"status": "collecting_cedula", "failed_attempts": 1, "attempts_left": 2},
    )
    body = api.client.get(f"/api/v1/calls/{call_id}").json()
    identity = body["identity"]
    assert identity["status"] == "collecting_cedula"
    assert identity["attempts_left"] == 2
    assert identity["cedula_match"] is False


def test_recording_availability_is_role_scoped(api, call_row) -> None:
    call_id = call_row("CALL-4200")
    api.state.services.calls_repo.update(call_id, recording_path="recording.wav")

    api.login("recepcion")
    reception = api.client.get(f"/api/v1/calls/{call_id}").json()
    assert reception["recording_available"] is False

    api.login("clinician")
    clinician = api.client.get(f"/api/v1/calls/{call_id}").json()
    assert clinician["recording_available"] is True


def test_call_filter_and_operator_actions(api, call_row) -> None:
    call_id = call_row("CALL-2000")
    token = api.login()
    assert api.client.get("/api/v1/calls?q=UNKNOWN").json() == []
    takeover = api.client.post(f"/api/v1/calls/{call_id}/takeover", headers={"X-CSRF-Token": token})
    assert takeover.status_code == 200
    assert takeover.json()["transferred"] is False
    returned = api.client.post(
        f"/api/v1/calls/{call_id}/return-to-agent", headers={"X-CSRF-Token": token}
    )
    assert returned.status_code == 200
    assert api.state.services.calls_repo.get(call_id).owner == "bot"


def test_approval_list_reject_reason_and_decision(api, call_row) -> None:
    call_id = call_row("CALL-3000", ended=False)
    approval_id = pending_approval(api, call_id)
    token = api.login()
    listing = api.client.get("/api/v1/approvals")
    assert listing.status_code == 200
    assert [item["id"] for item in listing.json()] == [approval_id]
    assert listing.json()[0]["action_text"].startswith("Cancelar cita")
    missing_reason = api.client.post(
        f"/api/v1/approvals/{approval_id}/decision",
        json={"decision": "reject"},
        headers={"X-CSRF-Token": token},
    )
    assert missing_reason.status_code == 422
    decided = api.client.post(
        f"/api/v1/approvals/{approval_id}/decision",
        json={"decision": "approve"},
        headers={"X-CSRF-Token": token},
    )
    assert decided.status_code == 200
    assert decided.json()["status"] == "approved"


def test_appointments_and_patients(api) -> None:
    api.login()
    appointments = api.client.get("/api/v1/appointments")
    assert appointments.status_code == 200
    assert len(appointments.json()) > 0
    first = appointments.json()[0]
    assert first["patient_name"]
    patient = api.client.get(f"/api/v1/patients/{first['patient_id']}")
    assert patient.status_code == 200
    assert patient.json()["birth_date"]


def test_audit_list_verify_and_export(api) -> None:
    api.state.services.audit.append(
        event="data.seeded", actor="test", call_id=None, payload={"tables": 3}
    )
    api.login()
    listing = api.client.get("/api/v1/audit")
    assert listing.status_code == 200
    events = [item["event"] for item in listing.json()]
    assert "data.seeded" in events
    assert len(listing.json()[0]["hash_short"]) == 8
    assert listing.json()[0]["hash"].startswith(listing.json()[0]["hash_short"])
    verified = api.client.get("/api/v1/audit/verify")
    assert verified.status_code == 200
    assert verified.json()["ok"] is True
    exported = api.client.get("/api/v1/audit/export.csv")
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("text/csv")
    assert "seq,ts,actor,event" in exported.text


def test_traces(api) -> None:
    call_id = api.state.services.calls.start(
        call_id="CALL-4000", channel="browser", caller_label="browser"
    ).id
    api.state.services.traces.add(
        TraceRecord(
            id=0,
            call_id=call_id,
            started_at=api.clock.now(),
            duration_ms=120,
            spans=({"name": "agent", "duration": 80},),
            tokens_in=10,
            tokens_out=5,
            model="fake",
            turn_idx=0,
        )
    )
    api.login()
    listing = api.client.get("/api/v1/traces")
    assert listing.status_code == 200
    assert listing.json()[0]["model"] == "fake"
    detail = api.client.get(f"/api/v1/traces/{listing.json()[0]['id']}")
    assert detail.status_code == 200
    assert detail.json()["spans"][0]["name"] == "agent"


def test_eval_routes(api, monkeypatch) -> None:
    api.login()
    scenarios = api.client.get("/api/v1/eval/scenarios")
    assert scenarios.status_code == 200
    assert len(scenarios.json()) >= 47
    assert api.client.get("/api/v1/eval/latest").json() is None
    assert api.client.get("/api/v1/eval/history").json() == []

    monkeypatch.setattr(eval_routes, "_audio_available", lambda: False)
    missing = api.client.post(
        "/api/v1/eval/run",
        json={"kind": "audio", "model": "fake"},
        headers={"X-CSRF-Token": api.csrf()},
    )
    assert missing.status_code == 409

    async def _noop(*args, **kwargs) -> None:
        return None

    monkeypatch.setattr(eval_routes, "_audio_available", lambda: True)
    monkeypatch.setattr(eval_routes, "_execute_eval", _noop)
    accepted = api.client.post(
        "/api/v1/eval/run",
        json={"kind": "audio", "model": "fake"},
        headers={"X-CSRF-Token": api.csrf()},
    )
    assert accepted.status_code == 202
    assert accepted.json()["run_id"]


def test_tts_preview_and_sip_status(api) -> None:
    token = api.login()
    preview = api.client.post(
        "/api/v1/tts/preview",
        json={"text": "Hola, buenos días."},
        headers={"X-CSRF-Token": token},
    )
    assert preview.status_code == 200
    assert preview.headers["content-type"].startswith("audio/wav")
    assert preview.content.startswith(b"RIFF")
    sip = api.client.get("/api/v1/sip/status")
    assert sip.status_code == 200
    assert sip.json()["enabled"] is False


def test_sse_replays_last_event(api) -> None:
    api.login()
    event_id = api.bus.emit("call.started", "CALL-5000", {"channel": "browser"})
    with api.client.stream(
        "GET",
        "/api/v1/events?call_id=CALL-5000",
        headers={"Last-Event-ID": str(event_id - 1)},
    ) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        data = ""
        for line in response.iter_lines():
            if line.startswith("data:"):
                data = line
                break
    assert '"type": "call.started"' in data
    assert '"call_id": "CALL-5000"' in data


def test_simulator_scenarios_and_play(api) -> None:
    token = api.login()
    scenarios = api.client.get("/api/v1/sim/scenarios")
    assert scenarios.status_code == 200
    ids = {item["id"] for item in scenarios.json()}
    assert {"agendar-limpieza", "precios-y-horarios", "emergencia-sangrado"} <= ids
    played = api.client.post(
        "/api/v1/sim/scenarios/precios-y-horarios/play",
        headers={"X-CSRF-Token": token},
    )
    assert played.status_code == 200
    call_id = played.json()["call_id"]
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if api.state.services.calls_repo.get(call_id) is not None:
            break
        time.sleep(0.05)
    assert api.state.services.calls_repo.get(call_id) is not None


def test_recording_is_served_only_to_clinical_roles(api, call_row) -> None:
    call_id = call_row("CALL-REC")
    path = api.settings.recordings_dir / f"{call_id}.wav"
    path.write_bytes(b"RIFF....WAVE")
    api.state.services.calls_repo.update(call_id, recording_path=path.name)

    api.login("recepcion")
    assert api.client.get(f"/api/v1/calls/{call_id}/recording").status_code == 403

    api.login("clinician")
    served = api.client.get(f"/api/v1/calls/{call_id}/recording")
    assert served.status_code == 200
    assert served.headers["content-type"].startswith("audio/wav")
    assert served.content == b"RIFF....WAVE"
    with api.engine.connect() as connection:
        events = [
            row[0]
            for row in connection.execute(
                text("select event from audit_events order by seq desc limit 50")
            )
        ]
    assert "recording.accessed" in events

    path.unlink()
    assert api.client.get(f"/api/v1/calls/{call_id}/recording").status_code == 404


def test_approval_exposes_human_action_and_agent_utterance(api, call_row) -> None:
    call_id = call_row("CALL-ACT", ended=False)
    approval_id = pending_approval(api, call_id)
    api.login()
    row = next(
        item for item in api.client.get("/api/v1/approvals").json() if item["id"] == approval_id
    )
    assert (
        row["action_text"]
        == "Cancelar cita del 2 dic 08:00 — Limpieza dental — Dra. Valeria Mendoza"
    )
    assert row["human_text"].startswith("Voy a cancelar su cita")


def test_trace_detail_adds_voice_spans_from_turn_latency(api) -> None:
    call_id = "CALL-VOICE"
    services = api.state.services
    services.calls.start(call_id=call_id, channel="browser", caller_label="browser")
    services.calls.append_turn(
        call_id=call_id,
        idx=0,
        role="agent",
        source="speech",
        text="Su cita quedó agendada.",
        started_ms=0,
        ended_ms=1500,
        endpoint_ms=120,
        stt_ms=200,
        llm_first_token_ms=80,
        llm_total_ms=500,
        tts_first_chunk_ms=60,
        first_audio_ms=600,
    )
    trace = services.traces.add(
        TraceRecord(
            id=0,
            call_id=call_id,
            started_at=api.clock.now(),
            duration_ms=1500,
            spans=(
                {
                    "name": "agent",
                    "start_ms": 0,
                    "end_ms": 1200,
                    "duration_ms": 1200,
                    "ok": True,
                    "data": {},
                },
            ),
            tokens_in=10,
            tokens_out=20,
            model="fake",
            turn_idx=0,
        )
    )
    api.login()
    body = api.client.get(f"/api/v1/traces/{trace.id}").json()
    by_name = {span["name"]: span for span in body["spans"]}
    assert set(by_name) >= {"endpoint", "stt", "llm", "tts", "agent"}
    assert by_name["stt"]["duration_ms"] == 200
    assert by_name["llm"]["duration_ms"] == 500


def test_trace_detail_hides_voice_spans_when_the_turn_does_not_match(api) -> None:
    call_id = "CALL-NOVOICE"
    services = api.state.services
    services.calls.start(call_id=call_id, channel="browser", caller_label="browser")
    services.calls.append_turn(
        call_id=call_id,
        idx=0,
        role="agent",
        source="speech",
        text="Turno con latencias.",
        started_ms=1000,
        ended_ms=2000,
        endpoint_ms=100,
        stt_ms=100,
        llm_total_ms=200,
        tts_first_chunk_ms=50,
    )
    trace = services.traces.add(
        TraceRecord(
            id=0,
            call_id=call_id,
            started_at=api.clock.now(),
            duration_ms=500,
            spans=(
                {
                    "name": "agent",
                    "start_ms": 0,
                    "end_ms": 500,
                    "duration_ms": 500,
                    "ok": True,
                    "data": {},
                },
            ),
            tokens_in=1,
            tokens_out=1,
            model="fake",
            turn_idx=9,
        )
    )
    api.login()
    body = api.client.get(f"/api/v1/traces/{trace.id}").json()
    assert [span["name"] for span in body["spans"]] == ["agent"]
