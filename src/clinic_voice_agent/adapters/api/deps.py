"""FastAPI dependencies and the shared application state (T14)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status

from clinic_voice_agent.adapters.api.auth import (
    COOKIE_NAME,
    CSRF_HEADER,
    SAFE_METHODS,
    AuthContext,
    AuthService,
    csrf_matches,
)
from clinic_voice_agent.application.agent import ClinicVoiceAgent
from clinic_voice_agent.application.event_bus import InMemoryEventBus
from clinic_voice_agent.application.services import ServiceBundle
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.clock import Clock

STATE_ATTR = "clinic"


@dataclass(slots=True)
class AppState:
    """Everything the routers need, built once in the lifespan."""

    settings: Settings
    agent: ClinicVoiceAgent
    services: ServiceBundle
    clock: Clock
    events: InMemoryEventBus
    auth: AuthService
    engine: Any
    chat_model: Any = None
    stt: Any = None
    tts: Any = None
    settings_store: Any = None
    secret_store: Any = None
    db_check: Callable[[], bool] | None = None
    demo: bool = False
    started_at: datetime | None = None
    background: set[Any] = field(default_factory=set)
    audiosocket: Any = None
    ami: Any = None
    # Scenario calls use their own scripted agent; keep it reachable for approvals.
    scenario_agents: dict[str, ClinicVoiceAgent] = field(default_factory=dict)

    def check_db(self) -> bool:
        """Run one trivial query to prove the database is reachable."""
        if self.db_check is not None:
            return self.db_check()
        from sqlalchemy import text  # noqa: PLC0415 - cheap local import

        try:
            with self.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except Exception:
            return False
        return True


def get_state(request: Request) -> AppState:
    """Return the application state attached by ``create_app``."""
    return getattr(request.app.state, STATE_ATTR)  # type: ignore[no-any-return]


StateDep = Annotated[AppState, Depends(get_state)]


def _token_from_request(request: Request) -> str | None:
    return request.cookies.get(COOKIE_NAME)


def current_auth(request: Request, state: StateDep) -> AuthContext:
    """Validate the session cookie and return the operator context."""
    auth = state.auth.authenticate(_token_from_request(request))
    if auth is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="not authenticated")
    return auth


AuthDep = Annotated[AuthContext, Depends(current_auth)]


def require_roles(*roles: str) -> Callable[..., AuthContext]:
    """Build a dependency that allows only the given operator roles."""
    allowed = frozenset(roles)

    def dependency(auth: AuthDep) -> AuthContext:
        if auth.user.role not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
        return auth

    return dependency


def csrf_guard(request: Request, auth: AuthDep) -> AuthContext:
    """Require ``X-CSRF-Token`` on unsafe methods (D26)."""
    if request.method.upper() not in SAFE_METHODS:
        supplied = request.headers.get(CSRF_HEADER)
        if not csrf_matches(auth.session.csrf_token, supplied):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="invalid csrf token")
    return auth


def write_auth(request: Request, auth: AuthDep) -> AuthContext:
    """Authenticated + CSRF checked dependency for state-changing routes."""
    return csrf_guard(request, auth)


WriteAuthDep = Annotated[AuthContext, Depends(write_auth)]


def state_events(state: AppState) -> InMemoryEventBus:
    """Convenience accessor for routers that only publish events."""
    return state.events


__all__ = [
    "STATE_ATTR",
    "AppState",
    "AuthDep",
    "StateDep",
    "WriteAuthDep",
    "current_auth",
    "get_state",
    "require_roles",
]
