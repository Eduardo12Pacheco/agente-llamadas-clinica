"""Login, logout and session introspection (D26, T14)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response, status

from clinic_voice_agent.adapters.api.auth import (
    COOKIE_NAME,
    AuthContext,
    AuthenticationError,
    RateLimitedError,
)
from clinic_voice_agent.adapters.api.deps import AuthDep, StateDep, WriteAuthDep
from clinic_voice_agent.adapters.api.schemas import (
    LoginRequest,
    LoginResponse,
    MeResponse,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _user_out(context: AuthContext) -> UserOut:
    return UserOut(id=context.user.id, username=context.user.username, role=context.user.role)


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest, request: Request, response: Response, state: StateDep
) -> LoginResponse:
    """Validate credentials, create a session and set the HttpOnly cookie."""
    ip = request.client.host if request.client is not None else "unknown"
    try:
        token, session, user = state.auth.login(payload.username, payload.password, ip=ip)
    except RateLimitedError as error:
        state.events.emit(
            "user.login_failed", None, {"username": payload.username, "reason": "rate_limited"}
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="too many login attempts",
            headers={"Retry-After": str(error.retry_after)},
        ) from error
    except AuthenticationError as error:
        state.services.audit.append(
            event="user.login_failed",
            actor=payload.username,
            call_id=None,
            payload={"reason": "invalid_credentials"},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid credentials"
        ) from error
    state.services.audit.append(
        event="user.login",
        actor=user.username,
        call_id=None,
        payload={"role": user.role},
    )
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=state.settings.session_ttl_h * 3600,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )
    return LoginResponse(
        user=UserOut(id=user.id, username=user.username, role=user.role),
        csrf_token=session.csrf_token,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request, response: Response, context: WriteAuthDep, state: StateDep
) -> Response:
    """Delete the current session and clear the cookie."""
    state.auth.logout(request.cookies.get(COOKIE_NAME))
    response.delete_cookie(COOKIE_NAME, path="/")
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=MeResponse)
async def me(context: AuthDep) -> MeResponse:
    """Return the logged-in operator and the CSRF token for unsafe requests."""
    return MeResponse(user=_user_out(context), csrf_token=context.session.csrf_token)


__all__ = ["router"]
