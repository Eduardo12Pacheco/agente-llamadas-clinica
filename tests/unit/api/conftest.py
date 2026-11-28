"""Fixtures for the operator API tests (T14)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from clinic_voice_agent.adapters.api.app import AppState, create_app
from clinic_voice_agent.adapters.api.auth import hash_password
from clinic_voice_agent.adapters.llm.fake import FakeChatModelPort
from clinic_voice_agent.adapters.persistence.db import make_engine, session_scope, upgrade_to_head
from clinic_voice_agent.adapters.persistence.models import User
from clinic_voice_agent.adapters.persistence.seed import seed_demo
from clinic_voice_agent.application.agent import AgentPorts
from clinic_voice_agent.application.event_bus import InMemoryEventBus
from clinic_voice_agent.bootstrap import build_agent, build_services
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.clock import DEMO_NOW, OffsetClock

PASSWORD = "clinic-test-password"  # noqa: S105 - test-only credential
USERS = ("recepcion", "clinician", "admin")


@dataclass(slots=True)
class ApiHarness:
    """Everything a test needs to drive and inspect one API instance."""

    app: Any
    client: TestClient
    state: AppState
    settings: Settings
    engine: Engine
    clock: OffsetClock
    bus: InMemoryEventBus

    def csrf(self, username: str = "recepcion") -> str:
        response = self.client.post(
            "/api/v1/auth/login", json={"username": username, "password": PASSWORD}
        )
        assert response.status_code == 200, response.text
        return str(response.json()["csrf_token"])

    def login(self, username: str = "recepcion") -> str:
        return self.csrf(username)

    @property
    def headers(self) -> dict[str, str]:
        return {"X-CSRF-Token": self.csrf()}


def _create_users(engine: Engine) -> None:
    hasher = hash_password(PASSWORD)
    with session_scope(engine) as session:
        for role in USERS:
            session.add(
                User(
                    username=role,
                    password_hash=hasher,
                    role=role,
                    disabled=False,
                    created_at=DEMO_NOW,
                )
            )


def build_harness(
    tmp_path: Path,
    *,
    llm_steps: list[dict[str, Any]] | None = None,
    sip_enabled: bool = False,
    audiosocket_port: int = 22040,
) -> ApiHarness:
    """Build an isolated API instance with seeded data and known operators."""
    home = tmp_path / "clinic-home"
    home.mkdir(parents=True, exist_ok=True)
    settings = Settings(
        home=home,
        demo=True,
        synthetic_data=True,
        llm_provider="fake",
        embed_provider="fake",
        stt_provider="fake",
        tts_engine="fake",
        identity_salt="test-salt",
        session_ttl_h=12,
        login_max_attempts=5,
        login_window_s=300,
        sip_enabled=sip_enabled,
        audiosocket_host="127.0.0.1",
        audiosocket_port=audiosocket_port,
    )
    upgrade_to_head(home)
    engine = make_engine(home)
    clock = OffsetClock(DEMO_NOW)
    seed_demo(engine, clock)
    _create_users(engine)
    services = build_services(engine, clock, settings)
    bus = InMemoryEventBus(clock)
    model = FakeChatModelPort(llm_steps or [{"text": "Hola, ¿en qué le puedo ayudar?"}])
    agent = build_agent(
        settings,
        AgentPorts(chat_model=model, clock=clock, services=services, event_bus=bus),
    )
    app = create_app(
        settings,
        agent=agent,
        services=services,
        clock=clock,
        event_bus=bus,
        engine=engine,
        chat_model=model,
    )
    client = TestClient(app)
    client.__enter__()
    return ApiHarness(
        app=app,
        client=client,
        state=app.state.clinic,
        settings=settings,
        engine=engine,
        clock=clock,
        bus=bus,
    )


@pytest.fixture
def api(tmp_path: Path) -> Iterator[ApiHarness]:
    """Default harness with one scripted agent sentence."""
    harness = build_harness(tmp_path)
    try:
        yield harness
    finally:
        harness.client.__exit__(None, None, None)


@pytest.fixture
def call_row(api: ApiHarness):
    """Create one ended call with a caller and an agent turn."""

    def factory(
        call_id: str = "CALL-0001",
        *,
        ended: bool = True,
        decisions: list[dict[str, Any]] | None = None,
    ) -> str:
        services = api.state.services
        services.calls.start(call_id=call_id, channel="browser", caller_label="browser")
        services.calls.append_turn(
            call_id=call_id,
            idx=0,
            role="caller",
            source="speech",
            text="Hola, quiero una cita",
            started_ms=0,
            ended_ms=1200,
        )
        services.calls.append_turn(
            call_id=call_id,
            idx=1,
            role="agent",
            source="text",
            text="Con gusto, ¿cuál es su cédula?",
            started_ms=1200,
            ended_ms=2400,
            first_audio_ms=900,
            decisions=decisions,
        )
        services.calls.attach_summary(call_id, "Resumen de la llamada de prueba.")
        if ended:
            services.calls.end(call_id, reason="hangup")
        return call_id

    return factory


def pending_approval(api: ApiHarness, call_id: str) -> str:
    """Create one pending approval through the service."""
    record = api.state.services.approvals.request(
        call_id=call_id,
        tool="cancel_appointment",
        args={"appointment_id": "A0001"},
        human_text=(
            "Voy a cancelar su cita de limpieza dental, el miércoles dos de diciembre "
            "a las ocho de la mañana. ¿Es correcto?"
        ),
        risk="high",
        rule_id="cancel_lt_24h",
        now=api.clock.now(),
    )
    return record.id


__all__ = ["PASSWORD", "ApiHarness", "build_harness", "pending_approval"]
