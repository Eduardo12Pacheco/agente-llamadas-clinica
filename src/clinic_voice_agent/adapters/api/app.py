"""FastAPI application factory for the operator API and SPA host (T14, D26)."""

from __future__ import annotations

import asyncio
import contextlib
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import structlog
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from clinic_voice_agent import __version__
from clinic_voice_agent.adapters.api import events, ws_call, ws_twilio
from clinic_voice_agent.adapters.api.auth import AuthService
from clinic_voice_agent.adapters.api.deps import AppState
from clinic_voice_agent.adapters.api.routes import (
    admin,
    appointments,
    approvals,
    audit,
    auth,
    calls,
    health,
    patients,
    policy,
    sim,
    sip,
    traces,
    tts,
)
from clinic_voice_agent.adapters.api.routes import (
    eval as eval_routes,
)
from clinic_voice_agent.adapters.api.routes import (
    settings as settings_routes,
)
from clinic_voice_agent.adapters.persistence.db import make_engine, upgrade_to_head
from clinic_voice_agent.adapters.persistence.repositories import (
    SessionRepository,
    UserRepository,
)
from clinic_voice_agent.adapters.persistence.secrets import FileSecretStore
from clinic_voice_agent.adapters.persistence.settings_store import SqliteSettingsStore
from clinic_voice_agent.adapters.telephony.ami import AmiClient
from clinic_voice_agent.adapters.telephony.audiosocket import (
    AudioSocketServer,
    AudioSocketTelephony,
)
from clinic_voice_agent.application.agent import AgentPorts, ClinicVoiceAgent
from clinic_voice_agent.application.event_bus import InMemoryEventBus
from clinic_voice_agent.application.services import ServiceBundle
from clinic_voice_agent.bootstrap import (
    build_agent,
    build_chat_model,
    build_services,
    build_tts,
)
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.clock import DEMO_NOW, Clock, OffsetClock, SystemClock

logger = structlog.get_logger(__name__)

API_PREFIX = "/api/v1"
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; connect-src 'self' ws: wss:; media-src 'self' blob:; "
        "worker-src 'self' blob:"
    ),
}
SPA_MISSING = (
    '<!doctype html><html lang="es"><meta charset="utf-8"><title>Ceibo Console</title>'
    '<body style="font-family: sans-serif; padding: 2rem">'
    "<h1>La interfaz web no está compilada</h1>"
    "<p>Ejecute <code>clinic-voice ui build</code> y vuelva a iniciar "
    "<code>clinic-voice serve</code>.</p></body></html>"
)


def static_dir() -> Path:
    """Return the built SPA directory (``src/clinic_voice_agent/web/static``)."""
    return Path(__file__).resolve().parents[2] / "web" / "static"


def build_app_state(
    settings: Settings,
    *,
    agent: ClinicVoiceAgent | None = None,
    services: ServiceBundle | None = None,
    clock: Clock | None = None,
    event_bus: InMemoryEventBus | None = None,
    engine: Any = None,
    chat_model: Any = None,
) -> AppState:
    """Build the shared API state, wiring adapters only in this layer."""
    resolved_engine = engine or make_engine(settings.data_dir)
    upgrade_to_head(settings.data_dir)
    resolved_clock = clock or (OffsetClock(DEMO_NOW) if settings.demo else SystemClock())
    resolved_services = services or build_services(resolved_engine, resolved_clock, settings)
    resolved_bus = event_bus or InMemoryEventBus(resolved_clock)
    secret_store = FileSecretStore(settings.secrets_path)
    resolved_model = chat_model
    if agent is None:
        resolved_model = resolved_model or build_chat_model(settings, secret_store=secret_store)
        agent = build_agent(
            settings,
            AgentPorts(
                chat_model=resolved_model,
                clock=resolved_clock,
                services=resolved_services,
                event_bus=resolved_bus,
            ),
        )
    return AppState(
        settings=settings,
        agent=agent,
        services=resolved_services,
        clock=resolved_clock,
        events=resolved_bus,
        auth=AuthService(
            UserRepository(resolved_engine),
            SessionRepository(resolved_engine),
            resolved_clock,
            settings,
        ),
        engine=resolved_engine,
        chat_model=resolved_model,
        tts=build_tts(settings),
        settings_store=SqliteSettingsStore(resolved_engine),
        secret_store=secret_store,
        demo=settings.demo,
        started_at=resolved_clock.now(),
    )


def create_app(
    settings: Settings,
    *,
    agent: ClinicVoiceAgent | None = None,
    services: ServiceBundle | None = None,
    clock: Clock | None = None,
    event_bus: InMemoryEventBus | None = None,
    engine: Any = None,
    chat_model: Any = None,
) -> FastAPI:
    """Create the FastAPI app with the documented routes and security headers."""
    state = build_app_state(
        settings,
        agent=agent,
        services=services,
        clock=clock,
        event_bus=event_bus,
        engine=engine,
        chat_model=chat_model,
    )

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        del app
        await state.agent.start()
        approval_task = asyncio.create_task(_expire_approvals(state), name="approvals-expiry")
        if state.settings.sip_enabled:
            await _start_audiosocket(state)
        try:
            yield
        finally:
            approval_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await approval_task
            if state.audiosocket is not None:
                await state.audiosocket.aclose()
                state.audiosocket = None
            for task in list(state.background):
                task.cancel()
            if state.background:
                await asyncio.gather(*state.background, return_exceptions=True)
            await state.agent.aclose()

    app = FastAPI(
        title="Clinic Voice API",
        version=__version__,
        description="Local-first receptionist voice agent for Clinica Dental Ceibo.",
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.clinic = state

    @app.middleware("http")
    async def security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response

    _include_routes(app)
    _mount_spa(app)
    return app


def _include_routes(app: FastAPI) -> None:
    for module in (
        health,
        auth,
        calls,
        approvals,
        appointments,
        patients,
        audit,
        traces,
        policy,
        admin,
        eval_routes,
        settings_routes,
        sip,
        tts,
        sim,
    ):
        app.include_router(module.router, prefix=API_PREFIX)
    app.include_router(events.router, prefix=API_PREFIX)
    app.include_router(ws_call.router, prefix=API_PREFIX)
    app.include_router(ws_twilio.router, prefix=API_PREFIX)


def _mount_spa(app: FastAPI) -> None:
    root = static_dir()
    worklets = root / "worklets"
    if worklets.is_dir():
        app.mount("/worklets", StaticFiles(directory=worklets), name="worklets")
    assets = root / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.api_route("/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    async def spa_fallback(full_path: str) -> Any:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not found")
        if full_path:
            if ".." in full_path.replace("\\", "/").split("/"):
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not found")
            resolved_root = root.resolve()
            candidate = (resolved_root / full_path).resolve()
            if (
                candidate == resolved_root or resolved_root in candidate.parents
            ) and candidate.is_file():
                return FileResponse(candidate)
        index = root / "index.html"
        if index.is_file():
            return FileResponse(index)
        return HTMLResponse(SPA_MISSING)


async def _start_audiosocket(state: AppState) -> None:
    """Start the Asterisk AudioSocket listener when SIP is enabled (T15)."""
    from clinic_voice_agent.adapters.api.voice import build_session_components  # noqa: PLC0415

    secret_store = state.secret_store or FileSecretStore(state.settings.secrets_path)
    secret = (
        state.settings.ami_secret.get_secret_value()
        if state.settings.ami_secret is not None
        else secret_store.get("ami_secret")
    )
    ami = (
        AmiClient(
            state.settings.ami_host,
            state.settings.ami_port,
            state.settings.ami_user,
            secret,
        )
        if secret
        else None
    )

    async def run_sip_call(telephony: AudioSocketTelephony) -> None:
        components, _degraded = await build_session_components(state)
        await state.agent.run_call(
            telephony,
            stt=components.stt,
            tts=components.tts,
            vad=components.vad,
        )

    server = AudioSocketServer(
        state.settings,
        run_sip_call,
        audit=state.services.audit,
        clock=state.clock,
        ami=ami,
    )
    port = await server.start()
    state.audiosocket = server
    state.ami = ami
    logger.info("sip.listener.ready", port=port)


async def _expire_approvals(state: AppState) -> None:
    while True:
        await asyncio.sleep(30)
        with contextlib.suppress(Exception):
            await state.agent.expire_approvals()


def dump_openapi(app: FastAPI) -> str:
    """Serialize the OpenAPI schema deterministically for ``docs/openapi.json``."""
    return json.dumps(app.openapi(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"


__all__ = ["API_PREFIX", "build_app_state", "create_app", "dump_openapi", "static_dir"]
