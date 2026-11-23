"""Authentication primitives for the local operator API (D26, T14).

Passwords are argon2id hashes; sessions store only the SHA-256 of a random
32-byte token. Login failures are rate-limited per ``(ip, username)`` with the
injected clock so tests can exercise the window deterministically.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

import argon2

from clinic_voice_agent.application.ports import SessionRepository, UserRepository
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.clock import Clock
from clinic_voice_agent.domain.models import SessionRecord, UserRecord

COOKIE_NAME = "clinic_session"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class AuthenticationError(Exception):
    """Invalid credentials, disabled account or expired session."""


class RateLimitedError(Exception):
    """Too many failed logins; ``retry_after`` is in seconds."""

    def __init__(self, retry_after: int) -> None:
        super().__init__("too many login attempts")
        self.retry_after = retry_after


@dataclass(frozen=True, slots=True)
class AuthContext:
    """A validated request identity."""

    user: UserRecord
    session: SessionRecord


def hash_password(password: str) -> str:
    """Hash one password with argon2id defaults."""
    return argon2.PasswordHasher().hash(password)


def token_sha256(token: str) -> str:
    """Return the stored digest of a session token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_session_token() -> str:
    """Return a new opaque session token."""
    return secrets.token_urlsafe(32)


def generate_csrf_token() -> str:
    """Return a new CSRF token."""
    return secrets.token_urlsafe(32)


def csrf_matches(expected: str, supplied: str | None) -> bool:
    """Constant-time CSRF comparison; a missing header never matches."""
    if not supplied:
        return False
    return hmac.compare_digest(expected, supplied)


class LoginRateLimiter:
    """Sliding-window failure counter keyed by ``(ip, username)``."""

    def __init__(self, clock: Clock, *, max_attempts: int, window_s: int) -> None:
        self._clock = clock
        self._max_attempts = max_attempts
        self._window_s = window_s
        self._failures: dict[tuple[str, str], list[datetime]] = {}

    def _recent(self, key: tuple[str, str], now: datetime) -> list[datetime]:
        cutoff = now - timedelta(seconds=self._window_s)
        recent = [stamp for stamp in self._failures.get(key, []) if stamp > cutoff]
        if recent:
            self._failures[key] = recent
        else:
            self._failures.pop(key, None)
        return recent

    def retry_after(self, key: tuple[str, str]) -> int | None:
        """Return seconds until the next attempt is allowed, or ``None``."""
        now = self._clock.now()
        recent = self._recent(key, now)
        if len(recent) < self._max_attempts:
            return None
        oldest = min(recent)
        remaining = self._window_s - int((now - oldest).total_seconds())
        return max(1, remaining)

    def record_failure(self, key: tuple[str, str]) -> None:
        """Record one failed attempt."""
        now = self._clock.now()
        recent = self._recent(key, now)
        recent.append(now)
        self._failures[key] = recent

    def clear(self, key: tuple[str, str]) -> None:
        """Forget failures after a successful login."""
        self._failures.pop(key, None)


class AuthService:
    """Login, session validation and logout against the repositories."""

    def __init__(
        self,
        users: UserRepository,
        sessions: SessionRepository,
        clock: Clock,
        settings: Settings,
    ) -> None:
        self._users = users
        self._sessions = sessions
        self._clock = clock
        self._settings = settings
        self._hasher = argon2.PasswordHasher()
        self._dummy_hash = self._hasher.hash("clinic-voice-dummy-password")
        self.rate_limiter = LoginRateLimiter(
            clock,
            max_attempts=settings.login_max_attempts,
            window_s=settings.login_window_s,
        )

    def login(
        self, username: str, password: str, *, ip: str
    ) -> tuple[str, SessionRecord, UserRecord]:
        """Validate credentials and create a session; returns the raw token."""
        key = (ip, username)
        retry_after = self.rate_limiter.retry_after(key)
        if retry_after is not None:
            raise RateLimitedError(retry_after)
        user = self._users.find_by_username(username)
        encoded = user.password_hash if user is not None else self._dummy_hash
        try:
            valid: bool = self._hasher.verify(encoded, password)
        except (argon2.exceptions.VerifyMismatchError, argon2.exceptions.InvalidHashError):
            valid = False
        if user is None or not valid or user.disabled:
            self.rate_limiter.record_failure(key)
            raise AuthenticationError("invalid credentials")
        self.rate_limiter.clear(key)
        now = self._clock.now()
        token = generate_session_token()
        record = SessionRecord(
            id=0,
            token_sha256=token_sha256(token),
            user_id=user.id,
            csrf_token=generate_csrf_token(),
            expires_at=now + timedelta(hours=self._settings.session_ttl_h),
            created_at=now,
        )
        return token, self._sessions.add(record), user

    def authenticate(self, token: str | None) -> AuthContext | None:
        """Return the session/user for a raw cookie token, or ``None``."""
        if not token:
            return None
        record = self._sessions.find_by_token_hash(token_sha256(token))
        if record is None:
            return None
        if record.expires_at <= self._clock.now():
            self._sessions.delete(record.token_sha256)
            return None
        user = self._users.get(record.user_id)
        if user is None or user.disabled:
            return None
        return AuthContext(user=user, session=record)

    def logout(self, token: str | None) -> None:
        """Delete the session for a raw cookie token if present."""
        if token:
            self._sessions.delete(token_sha256(token))


__all__ = [
    "COOKIE_NAME",
    "CSRF_HEADER",
    "SAFE_METHODS",
    "AuthContext",
    "AuthService",
    "AuthenticationError",
    "LoginRateLimiter",
    "RateLimitedError",
    "csrf_matches",
    "generate_csrf_token",
    "generate_session_token",
    "hash_password",
    "token_sha256",
]
